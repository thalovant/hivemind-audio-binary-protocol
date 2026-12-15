"""TTS for ``speak:synth``: one synthesis per sentence and voice, shared, prefetched, answered in order.

A satellite asks for each reply sentence's audio with ``speak:synth``, one network round trip after the hub forwarded
the sentence. With ``tts_prefetch`` on, ``TTSHandler`` synthesises it as soon as the hub forwards it, and the later
``speak:synth`` joins that synthesis (``SharedSynth``) instead of starting its own. Syntheses run in the order their
sentences were seen (``SynthGate``) and a client's answers leave in the order it asked (``SynthTurns``).
``AudioBinaryProtocol`` registers the bus handlers and only delegates to it.
"""
import heapq
import itertools
import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

import pybase64
from hivemind_bus_client.message import HiveMessage, HiveMessageType, HiveMindBinaryPayloadType
from hivemind_core.protocol import HiveMindClientConnection
from ovos_bus_client.message import Message
from ovos_bus_client.util import get_message_lang
from ovos_plugin_manager.utils.tts_cache import hash_sentence
from ovos_utils.log import LOG


def _unlink_quietly(path: str) -> None:
    """Delete ``path``, ignoring a file that is already gone."""
    try:
        os.unlink(path)
    except OSError:
        pass


# A client that may ask for ``speak:synth`` gets every ``speak`` addressed to it
# synthesised ahead (``tts_prefetch``), so its ``speak:synth`` for the same
# sentence is answered from the TTS cache, or joins the synthesis already
# running, instead of starting a new one after a network round trip.
#: A reply sentence, under both spellings: ovos-core emits ``ovos.utterance.speak``
#: and, while its legacy bus names are on, ``speak`` as well (one synthesis).
PREFETCH_MSG_TYPES = ("speak", "ovos.utterance.speak")
SYNTH_MSG_TYPE = "speak:synth"
#: Default number of threads that synthesise ahead.
PREFETCH_WORKERS = 2
#: Default number of syntheses this hub runs at once (``tts_synth_concurrency``).
#: The TTS engine (phoonnx) uses every core it has, so a second synthesis at
#: the same time only slows the first: the reply's first sentence is never
#: shared with a later one. Syntheses wait in the order their sentences came.
SYNTH_CONCURRENCY = 1
#: How long a synthesis whose turn has come waits for an earlier sentence
#: whose place is taken but which has not reached ``SynthGate`` yet: two
#: prefetch threads start together, and the later sentence's thread can get
#: there first (seconds).
SYNTH_ORDER_GRACE = 0.2
#: At most this many prefetches wait for a thread; more are not started.
PREFETCH_MAX_PENDING = 32
#: How long a ``speak:synth`` waits for a synthesis already running for the
#: same sentence before it gives up and synthesises on its own (seconds).
SYNTH_JOIN_TIMEOUT = 30.0
#: How long a finished synthesis stays joinable by key, which matters when the
#: TTS plugin's own cache is off (seconds), and how many such results are kept.
SYNTH_RESULT_TTL = 60.0
SYNTH_RESULT_MAX = 256
#: Threads that answer ``speak:synth`` requests. The agent bus calls its
#: handlers one at a time on the thread that also forwards every bus message
#: to the clients, so the synthesis must not run there.
SYNTH_ANSWER_WORKERS = 4
#: When this many answers are already queued, the next request is answered on
#: the bus thread, as it was before answers had threads of their own.
SYNTH_ANSWER_MAX_PENDING = 64


@dataclass
class SharedSynth:
    """One synthesis of one sentence in one voice, shared by everyone who asks.

    The first caller for a key owns it and runs the TTS plugin; every other
    caller for the same key waits on ``done`` and takes the same file.
    """
    done: threading.Event = field(default_factory=threading.Event)
    wav: Optional[str] = None
    error: Optional[BaseException] = None
    finished_at: float = 0.0
    prefetched: bool = False


class SynthGate:
    """At most ``slots`` syntheses at once, the earliest sentence first.

    ``reserve()`` gives each synthesis its place when its sentence is seen
    (a ``speak`` forwarded, a ``speak:synth`` received), on the agent bus
    thread, so places follow the order the sentences were said. The threads
    that synthesise start later and can reach ``turn()`` in another order:
    the second sentence's thread may arrive first. So a free slot goes to the
    lowest place waiting, and only once every lower place still on its way
    has arrived, been ``release()``d, or had ``grace`` seconds to arrive.
    """

    def __init__(self, slots: int, grace: float = SYNTH_ORDER_GRACE) -> None:
        """
        Args:
            slots: Syntheses allowed at once (at least 1).
            grace: Seconds a synthesis whose turn has come waits for an
                earlier place still on its way.
        """
        self._cond = threading.Condition()
        self._slots = max(1, slots)
        self._grace = max(0.0, grace)
        self._busy = 0
        self._waiting: List[int] = []
        self._running: Set[int] = set()
        self._open: Set[int] = set()
        self._places = itertools.count()

    def reserve(self) -> int:
        """Take the next place. Its holder calls ``turn()`` to synthesise, or
        ``release()`` when it will not.

        Returns:
            int: The place; lower goes first.
        """
        with self._cond:
            order = next(self._places)
            self._open.add(order)
            return order

    def release(self, order: Optional[int]) -> None:
        """Say that ``order`` will not come to ``turn()`` (any more), so the
        places after it do not wait for it. Safe to call more than once.

        Args:
            order: A place from ``reserve()``, or ``None``.
        """
        if order is None:
            return
        with self._cond:
            if order in self._open:
                self._open.discard(order)
                self._cond.notify_all()

    def _on_its_way(self, order: int) -> List[int]:
        """Lower places reserved but neither running nor released."""
        return [o for o in self._open if o < order and o not in self._running]

    @contextmanager
    def turn(self, order: int) -> Iterator[None]:
        """Hold a slot for one synthesis, once every earlier place has had
        its turn or given it up.

        Args:
            order: The synthesis's place; lower goes first.
        """
        with self._cond:
            heapq.heappush(self._waiting, order)
            deadline: Optional[float] = None
            while True:
                if self._busy < self._slots and self._waiting[0] == order:
                    late = self._on_its_way(order)
                    if not late:
                        break
                    now = time.monotonic()
                    if deadline is None:
                        deadline = now + self._grace
                    if now >= deadline:
                        # they missed their place; they still go by order
                        # when they come, but nobody waits for them again
                        self._open.difference_update(late)
                        break
                    self._cond.wait(deadline - now)
                else:
                    self._cond.wait()
            heapq.heappop(self._waiting)
            self._busy += 1
            self._running.add(order)
            self._cond.notify_all()
        try:
            yield
        finally:
            with self._cond:
                self._busy -= 1
                self._running.discard(order)
                self._open.discard(order)
                self._cond.notify_all()


@dataclass
class SynthTurns:
    """One client's ``speak:synth`` answers not sent yet, in the order asked.

    ``pending`` holds the tickets in arrival order. An answer that is ready
    before the ones ahead of it is parked in ``ready`` (``None`` for a failed
    one), and the thread that finished it goes back to work; whoever
    completes the head of ``pending`` sends every answer it unblocks
    (``flushing`` marks that one thread). ``deadlines`` says how long the
    head may hold the answers behind it.
    """
    pending: List[int] = field(default_factory=list)
    ready: Dict[int, Optional[HiveMessage]] = field(default_factory=dict)
    deadlines: Dict[int, float] = field(default_factory=dict)
    flushing: bool = False
    timer_for: Optional[int] = None


class TTSHost:
    """What ``TTSHandler`` needs from the protocol that owns it (``AudioBinaryProtocol`` provides all of it)."""

    plugins: Any  # ``.tts`` is the TTS plugin
    config: Dict[str, Any]  # the plugin's config block
    hm_protocol: Any  # ``.clients`` maps a peer to its connection

    def transform_dialogs(self, utterance: str, lang: str) -> Tuple[str, Dict]:
        """Run the dialog transformers over a sentence."""
        raise NotImplementedError

    def transform_tts_audio(self, wav: str) -> str:
        """Run the TTS transformers over a synthesised file (on a copy)."""
        raise NotImplementedError

    def _answer_speak_synth(self, message: Message, client: HiveMindClientConnection, ticket: int, pooled: bool,
                            order: Optional[int] = None) -> None:
        """The answer thread's job (``TTSHandler.answer_speak_synth``). Called through the host so that a test can
        replace the thread's work."""
        raise NotImplementedError


class TTSHandler:
    """Synthesises, shares, prefetches and delivers the audio of ``speak:synth`` requests."""

    def __init__(self, host: TTSHost) -> None:
        """
        Args:
            host: The protocol that owns this handler.
        """
        self.host = host

    def get_tts(self, message: Optional[Message] = None, order: Optional[int] = None) -> str:
        """
        Generate TTS audio for the given utterance.

        Args:
            message (Message, optional): A Mycroft Message object containing the 'utterance' key.
            order (int, optional): The request's place among syntheses
                (``_next_synth_order()``); taken now when not given.

        Returns:
            str: Path to the generated audio file. Usually the TTS plugin's
            cache file, as before. A request that stopped waiting for a
            synthesis still running gets a file made for it only
            (``_synth_private()``): that file is the caller's, and nothing
            here deletes it.
        """
        utterance = message.data['utterance']
        ctxt = self.host.plugins.tts._get_ctxt({"message": message})
        wav = str(self._synth_shared(utterance, ctxt, order=order))
        try:
            path = self.host.transform_tts_audio(wav)
        except BaseException:
            self._discard_private(wav)
            raise
        if path == wav:
            self._hand_over_private(wav)
        else:  # the caller gets the transformed copy: the private source is spent
            self._discard_private(wav)
        return path

    # one synthesis per sentence and voice, shared
    def _ensure_synth_state(self) -> None:
        """Create the shared-synthesis state once per instance.

        Kept out of the dataclass fields so the constructor signature, which
        hivemind-plugin-manager calls with keyword arguments, does not change.
        """
        if getattr(self, "_synths_lock", None) is not None:
            return
        self._synths_lock = threading.Lock()
        self._synths: Dict[Tuple[str, str], SharedSynth] = {}
        # per client: (TTS voice language, dialog transformer language) its
        # last speak:synth resolved to
        self._synth_langs: Dict[str, Tuple[str, Optional[str]]] = {}
        self._prefetch_pool: Optional[ThreadPoolExecutor] = None
        self._prefetch_pending = 0
        # per client, the order its speak:synth requests came in, so their
        # answers leave in that order (see _take_synth_turn)
        self._synth_turns_cond = threading.Condition()
        self._synth_turns: Dict[str, SynthTurns] = {}
        self._synth_tickets = itertools.count()
        # private synthesis files (_synth_private) still to delete, by the
        # path a reader gets, with every path made for it
        self._private_wavs: Dict[str, List[str]] = {}
        self._answer_pool: Optional[ThreadPoolExecutor] = None
        self._answers_pending = 0
        # syntheses run at most tts_synth_concurrency at once, earliest first
        self._synth_gate = SynthGate(int(self.host.config.get("tts_synth_concurrency", SYNTH_CONCURRENCY)))

    def _next_synth_order(self) -> int:
        """The next place among syntheses: the earlier a sentence was seen,
        the sooner it is synthesised (``SynthGate``). Whoever takes one
        either synthesises with it or gives it back
        (``SynthGate.release()``)."""
        self._ensure_synth_state()
        return self._synth_gate.reserve()

    def _synth_key(self, utterance: str, ctxt: Any) -> Tuple[str, str]:
        """The TTS cache's own identity of a sentence: voice (plugin, voice,
        language) and the sentence's hash."""
        return str(ctxt.tts_id), hash_sentence(utterance)

    def _forget_old_synths(self, now: float) -> None:
        """Drop finished results past their TTL, and the oldest beyond the cap.

        Called with ``_synths_lock`` held.
        """
        ttl = float(self.host.config.get("tts_result_ttl", SYNTH_RESULT_TTL))
        for key in [k for k, s in self._synths.items()
                    if s.done.is_set() and now - s.finished_at > ttl]:
            self._synths.pop(key, None)
        finished = [(s.finished_at, k) for k, s in self._synths.items() if s.done.is_set()]
        excess = len(finished) - SYNTH_RESULT_MAX
        if excess > 0:
            for _, key in sorted(finished)[:excess]:
                self._synths.pop(key, None)

    def _synth_shared(self, utterance: str, ctxt: Any, prefetch: bool = False,
                      order: Optional[int] = None) -> Optional[str]:
        """Synthesise ``utterance`` once, however many callers ask for it.

        The first caller for a (voice, sentence) key runs the TTS plugin; a
        caller that arrives while it runs waits for it and takes the same
        file, and one that arrives later takes the finished file for
        ``tts_result_ttl`` seconds (the plugin's own cache, when on, keeps it
        longer).

        A prefetch that finds the sentence already synthesised or running
        returns at once: nobody waits for its result, and waiting would hold a
        prefetch thread that the next sentence of the reply needs.

        A failed shared synthesis is not reused: the caller tries once more,
        as the new owner or by joining whoever took over. A shared synthesis
        still running after ``tts_join_timeout`` is left alone: the caller
        synthesises into a file of its own (``_synth_private()``), since the
        TTS cache path of the sentence is the one the owner is still writing.

        Args:
            utterance: The sentence to speak, after dialog transformers.
            ctxt: The TTS plugin's context for this request (voice, language).
            prefetch: True when nobody has asked for the audio yet.
            order: The caller's place among syntheses (``SynthGate``); a
                new one, after every earlier caller, when not given.

        Returns:
            Optional[str]: Path to the synthesised audio file. ``None`` only
            for a prefetch that found another synthesis of the sentence still
            running.
        """
        self._ensure_synth_state()
        if order is None:
            order = self._next_synth_order()
        try:
            return self._synth_shared_in_order(utterance, ctxt, prefetch, order)
        finally:
            self._synth_gate.release(order)

    def _synth_shared_in_order(self, utterance: str, ctxt: Any, prefetch: bool,
                               order: int) -> Optional[str]:
        """``_synth_shared()`` with the caller's place taken.

        Args:
            utterance: The sentence to speak, after dialog transformers.
            ctxt: The TTS plugin's context for this request (voice, language).
            prefetch: True when nobody has asked for the audio yet.
            order: The caller's place among syntheses (``SynthGate``).

        Returns:
            Optional[str]: As ``_synth_shared()``.
        """
        key = self._synth_key(utterance, ctxt)
        timeout = float(self.host.config.get("tts_join_timeout", SYNTH_JOIN_TIMEOUT))
        started = time.monotonic()
        for _attempt in range(2):
            with self._synths_lock:
                self._forget_old_synths(time.monotonic())
                shared = self._synths.get(key)
                reusable = shared is not None and (
                    not shared.done.is_set()
                    or (shared.error is None and shared.wav is not None
                        and os.path.isfile(shared.wav)))
                owner = not reusable
                if owner:
                    shared = SharedSynth(prefetched=prefetch)
                    self._synths[key] = shared

            if owner:
                return self._synth_owned(key, shared, utterance, ctxt, order)
            if prefetch:
                return shared.wav

            # waiting on another synthesis: the places after this one go on
            self._synth_gate.release(order)
            ran = "prefetched" if shared.prefetched else "running"
            remaining = max(0.0, timeout - (time.monotonic() - started))
            if shared.done.wait(remaining) and shared.error is None and shared.wav:
                LOG.debug(f"TTS shared ({ran}, waited {time.monotonic() - started:.3f}s): {key[1]}")
                return shared.wav
            if not shared.done.is_set():
                break  # still running: its cache file is not ours to write
            LOG.warning(f"TTS shared synthesis failed ({ran}), synthesising again: {key[1]}")

        LOG.warning(f"TTS shared synthesis unusable after {time.monotonic() - started:.3f}s, "
                    f"synthesising into a file of its own: {key[1]}")
        return self._synth_private(utterance, ctxt, order)

    def _synth_owned(self, key: Tuple[str, str], shared: SharedSynth,
                     utterance: str, ctxt: Any, order: int) -> str:
        """Run the TTS plugin for a shared synthesis this caller owns, and
        publish the outcome to everyone waiting on it.

        Args:
            key: The shared-synthesis key (voice, sentence hash).
            shared: The entry this caller created for ``key``.
            utterance: The sentence to speak.
            ctxt: The TTS plugin's context (voice, language).
            order: The caller's place among syntheses (``SynthGate``).

        Returns:
            str: Path to the synthesised audio file (the TTS cache's path).
        """
        try:
            with self._synth_gate.turn(order):
                wav, _ = self.host.plugins.tts.synth(utterance, ctxt)
            shared.wav = str(wav)
            return shared.wav
        except BaseException as e:
            shared.error = e
            with self._synths_lock:
                if self._synths.get(key) is shared:
                    self._synths.pop(key, None)
            raise
        finally:
            shared.finished_at = time.monotonic()
            shared.done.set()

    def _synth_private(self, utterance: str, ctxt: Any, order: int) -> str:
        """Synthesise into a temporary file no other synthesis writes.

        Used when a shared synthesis of the same sentence is still running:
        ``TTS.synth()`` would write the sentence's TTS cache file, which the
        running synthesis has open, and truncate it under the reader.

        Args:
            utterance: The sentence to speak.
            ctxt: The TTS plugin's context (voice, language).
            order: The caller's place among syntheses (``SynthGate``).

        Returns:
            str: Path to the synthesised audio file.
        """
        tts = self.host.plugins.tts
        ext = getattr(tts, "audio_ext", None) or "wav"
        fd, path = tempfile.mkstemp(prefix="tts-", suffix=f".{ext}")
        os.close(fd)
        try:
            with self._synth_gate.turn(order):
                wav, _ = tts.get_tts(utterance, path, **ctxt.synth_kwargs)
        except BaseException:
            _unlink_quietly(path)
            raise
        wav = str(wav)
        with self._synths_lock:
            self._private_wavs[wav] = sorted({path, wav})
        return wav

    def _discard_private(self, wav: str) -> None:
        """Delete ``wav`` if ``_synth_private()`` made it: nobody else reads
        it. A shared TTS cache file is never deleted.

        Args:
            wav: A path ``_synth_shared()`` returned.
        """
        with self._synths_lock:
            paths = self._private_wavs.pop(wav, None)
        for path in paths or ():
            _unlink_quietly(path)

    def _hand_over_private(self, wav: str) -> None:
        """Stop tracking ``wav`` without deleting it: ``get_tts()`` gave it
        to its caller.

        Args:
            wav: A path ``_synth_shared()`` returned.
        """
        with self._synths_lock:
            self._private_wavs.pop(wav, None)

    def _read_tts(self, message: Message, order: Optional[int] = None) -> Tuple[bytes, str]:
        """Synthesise ``message``'s utterance like ``get_tts()`` and read the
        audio, deleting the file afterwards when it was made for this caller
        only (``_synth_private()``).

        Args:
            message: A message whose ``data.utterance`` is the sentence.
            order: The caller's place among syntheses (``SynthGate``).

        Returns:
            Tuple[bytes, str]: The audio, and the path it was read from.
        """
        utterance = message.data['utterance']
        ctxt = self.host.plugins.tts._get_ctxt({"message": message})
        wav = str(self._synth_shared(utterance, ctxt, order=order))
        try:
            path = self.host.transform_tts_audio(wav)
            with open(path, "rb") as f:
                return f.read(), path
        finally:
            self._discard_private(wav)

    # prefetch
    def _synth_clients(self, message: Message) -> List[HiveMindClientConnection]:
        """The connected clients a ``speak`` is a reply to and that may ask
        for its audio with ``speak:synth``.

        Mirrors how the agent protocol delivers a response: to the peers its
        destination names, never for a message whose source is a connected
        peer (that is a request on its way in). Only a client whose
        ``allowed_types`` admits ``speak:synth`` could ask for the audio, so
        nobody else costs a synthesis.
        """
        clients = getattr(self.host.hm_protocol, "clients", None) or {}
        destination = message.context.get("destination") or []
        if not isinstance(destination, list):
            destination = [destination]
        source = message.context.get("source")
        if isinstance(source, str) and source in clients:
            return []
        found = []
        for peer in destination:
            client = clients.get(peer) if isinstance(peer, str) else None
            if client is None:
                continue
            if SYNTH_MSG_TYPE in (getattr(client, "allowed_types", None) or []):
                found.append(client)
        return found

    def _synth_message_for(self, message: Message,
                           client: HiveMindClientConnection) -> Message:
        """The ``speak:synth`` this client is expected to send for ``message``.

        hivemind-core gives a client's bus message the connection's session
        (the one its HELLO set) overlaid with what the message declares, and
        the TTS voice and language come from that session. A client that sent
        ``speak:synth`` before is assumed to send the same language again;
        otherwise the connection's session decides, as it does for a client
        that names only its session id (a Thalovant Mini).

        Two languages are predicted, as the request will resolve them: the
        TTS voice's (the session's, ``TTS._get_ctxt()``) and the dialog
        transformers' (``get_message_lang()``: the request's ``data.lang``,
        else its session's). The reply's own ``data.lang`` is not used: a
        client asks in its own language, whatever the reply was tagged with,
        and dialog transformers that rewrite by language would otherwise give
        the prefetch and the request different sentences, hence different
        cache keys.
        """
        session = client.sess.serialize()
        # hivemind-core gives a non-admin client's session id its own
        # namespace, so even a client that declares "default" never reads the
        # hub's default session; only the id's kind matters here (the session
        # is read from the message unless the id is "default").
        if not getattr(client, "is_admin", False) and session.get("session_id") == "default":
            session["session_id"] = f"{client.peer}:default"
        tts_lang, request_lang = self._synth_langs.get(client.peer) or (None, None)
        if tts_lang:
            session["lang"] = tts_lang
        data = {"utterance": message.data["utterance"]}
        lang = request_lang or session.get("lang")
        if lang:
            data["lang"] = lang
        return Message(SYNTH_MSG_TYPE, data,
                       {"session": session, "source": client.peer,
                        "destination": "audio"})

    def _remember_synth_lang(self, message: Message) -> None:
        """Note the languages a client's own ``speak:synth`` resolves to (the
        TTS voice's and the dialog transformers'), so the next prefetch for
        that client uses the same."""
        self._ensure_synth_state()
        source = message.context.get("source")
        if not isinstance(source, str):
            return
        try:
            tts_lang = self.host.plugins.tts._get_ctxt({"message": message}).lang
            request_lang = get_message_lang(message)
        except Exception:
            return
        if isinstance(tts_lang, str) and tts_lang:
            self._synth_langs.pop(source, None)
            if len(self._synth_langs) >= SYNTH_RESULT_MAX:
                self._synth_langs.pop(next(iter(self._synth_langs)))
            self._synth_langs[source] = (
                tts_lang, request_lang if isinstance(request_lang, str) else None)

    def handle_speak_prefetch(self, message: Message) -> None:
        """Start synthesising a ``speak`` for the clients that will ask for it.

        Runs on the agent bus thread, so it only queues the work. The result
        lands in the TTS plugin's cache, and in the shared synthesis that the
        client's ``speak:synth`` joins.
        """
        utterance = message.data.get("utterance")
        if not isinstance(utterance, str) or not utterance.strip():
            return
        self._ensure_synth_state()
        for client in self._synth_clients(message):
            with self._synths_lock:
                if self._prefetch_pending >= PREFETCH_MAX_PENDING:
                    LOG.warning("TTS prefetch queue full, not synthesising ahead")
                    return
                self._prefetch_pending += 1
                if self._prefetch_pool is None:
                    workers = int(self.host.config.get("tts_prefetch_workers", PREFETCH_WORKERS))
                    self._prefetch_pool = ThreadPoolExecutor(
                        max_workers=max(1, workers), thread_name_prefix="tts-prefetch")
                pool = self._prefetch_pool
            order = self._next_synth_order()
            try:
                pool.submit(self._prefetch, self._synth_message_for(message, client), order)
            except Exception as e:
                self._synth_gate.release(order)
                with self._synths_lock:
                    self._prefetch_pending -= 1
                LOG.warning(f"TTS prefetch not started: {e}")

    def _prefetch(self, synth_message: Message, order: int) -> None:
        """Synthesise one sentence ahead, as ``handle_speak_synth`` would.

        Args:
            synth_message: The ``speak:synth`` the client is expected to send.
            order: The sentence's place among syntheses, taken when its
                ``speak`` was seen.
        """
        try:
            lang = get_message_lang(synth_message)
            utterance, _ = self.host.transform_dialogs(synth_message.data["utterance"], lang)
            ctxt = self.host.plugins.tts._get_ctxt({"message": synth_message})
            start = time.monotonic()
            if self._synth_shared(utterance, ctxt, prefetch=True, order=order) is None:
                LOG.debug("TTS prefetch skipped, the sentence is already being synthesised")
                return
            LOG.debug(f"TTS prefetched in {time.monotonic() - start:.3f}s for "
                      f"{synth_message.context.get('source')}")
        except Exception as e:
            LOG.warning(f"TTS prefetch failed: {e}")
        finally:
            self._synth_gate.release(order)
            with self._synths_lock:
                self._prefetch_pending -= 1

    def get_b64_tts(self, message: Optional[Message] = None) -> str:
        """
        Generate TTS audio and return it as a Base64-encoded string.

        Args:
            message (Message, optional): A Mycroft Message object containing the 'utterance' key.

        Returns:
            str: Base64-encoded TTS audio data.
        """
        audio, _ = self._read_tts(message)

        s = time.monotonic()
        encoded = pybase64.b64encode(audio).decode("utf-8")
        LOG.debug(f"b64 encoding took: {time.monotonic() - s} seconds")

        return encoded

    def handle_speak_b64(self, message: Message):
        client = self.host.hm_protocol.clients[message.context["source"]]

        msg: Message = message.reply("speak:b64_audio.response", message.data)
        msg.data["audio"] = self.get_b64_tts(message)
        if msg.context.get("destination") is None:
            msg.context["destination"] = "audio"  # ensure not treated as a broadcast
        payload = HiveMessage(HiveMessageType.BUS, msg)
        client.send(payload)

    # answers in the order asked
    def _take_synth_turn(self, peer: str) -> int:
        """Give a client's ``speak:synth`` its place among that client's
        answers not sent yet.

        With shared and prefetched syntheses, a later sentence is often ready
        first. A satellite plays the audio in the order it arrives (the WAV
        metadata does not say which request it answers), so each answer
        leaves after the earlier ones (``_deliver_answer()``).

        Args:
            peer: The requesting client's peer id.

        Returns:
            int: The request's ticket, unique across clients.
        """
        self._ensure_synth_state()
        timeout = float(self.host.config.get("tts_join_timeout", SYNTH_JOIN_TIMEOUT))
        with self._synth_turns_cond:
            turns = self._synth_turns.setdefault(peer, SynthTurns())
            ticket = next(self._synth_tickets)
            turns.pending.append(ticket)
            turns.deadlines[ticket] = time.monotonic() + timeout
            return ticket

    def _deliver_answer(self, client: HiveMindClientConnection, ticket: int,
                        payload: Optional[HiveMessage]) -> None:
        """Hand in a request's answer (``None`` when it failed) and send every
        answer of the client that is now in order. Never waits for an
        earlier answer: one not ready yet is parked, and sent by whoever
        completes the answer ahead of it, or when that one's deadline
        (``tts_join_timeout`` after it was asked) passes.

        Args:
            client: The requesting connection.
            ticket: The request's ticket from ``_take_synth_turn()``.
            payload: The binary ``TTS_AUDIO`` message, or ``None``.
        """
        peer = client.peer
        with self._synth_turns_cond:
            turns = self._synth_turns.get(peer)
            late = turns is None or ticket not in turns.pending
            if not late:
                turns.ready[ticket] = payload
        if late:
            if payload is not None:
                LOG.warning(f"speak:synth answer for {peer} sent out of order, "
                            f"after the ones behind it")
                client.send(payload)
            return
        self._flush_answers(client)

    def _flush_answers(self, client: HiveMindClientConnection) -> None:
        """Send the client's answers that are next in order, one thread at a
        time, then arrange for an overdue head to be given up on."""
        peer = client.peer
        with self._synth_turns_cond:
            turns = self._synth_turns.get(peer)
            if turns is None or turns.flushing:
                return
            turns.flushing = True
        while True:
            with self._synth_turns_cond:
                if not turns.pending or turns.pending[0] not in turns.ready:
                    turns.flushing = False
                    if not turns.pending:
                        if self._synth_turns.get(peer) is turns:
                            self._synth_turns.pop(peer, None)
                        return
                    head = turns.pending[0]
                    if turns.ready and turns.timer_for != head:
                        turns.timer_for = head
                        delay = max(0.0, turns.deadlines.get(head, 0.0) - time.monotonic())
                        timer = threading.Timer(delay, self._give_up_on, args=(client, head))
                        timer.daemon = True
                        timer.start()
                    return
                ticket = turns.pending.pop(0)
                turns.deadlines.pop(ticket, None)
                payload = turns.ready.pop(ticket)
            if payload is not None:
                client.send(payload)

    def _give_up_on(self, client: HiveMindClientConnection, ticket: int) -> None:
        """An answer is still owed past its deadline: let the ones behind it
        go. If it comes later, it is sent then (``_deliver_answer()``)."""
        with self._synth_turns_cond:
            turns = self._synth_turns.get(client.peer)
            if turns is None or not turns.pending or turns.pending[0] != ticket \
                    or ticket in turns.ready:
                return
            turns.pending.pop(0)
            turns.deadlines.pop(ticket, None)
        LOG.warning(f"an earlier speak:synth of {client.peer} is still unanswered "
                    f"after its deadline, sending the ones behind it")
        self._flush_answers(client)

    def handle_speak_synth(self, message: Message) -> None:
        """Answer a client's ``speak:synth`` with the sentence's WAV, as a
        binary ``TTS_AUDIO`` message, in the order the client asked.

        Runs on the agent bus thread, which also forwards every bus message
        to the clients (hivemind-ovos-agent-plugin calls its handlers one at
        a time). So it only takes the request's place in the client's order
        and records the request's languages (``_remember_synth_lang()``),
        here, in arrival order, and leaves the synthesis to
        ``_answer_speak_synth()`` on a thread of its own. The bus thread goes
        on forwarding the reply's next sentences, and starting their
        prefetch, meanwhile.

        Args:
            message: The client's ``speak:synth`` (``data.utterance``).
        """
        client = self.host.hm_protocol.clients[message.context["source"]]
        ticket = self._take_synth_turn(client.peer)
        order = self._next_synth_order()
        self._remember_synth_lang(message)
        claimed = threading.Lock()

        def answer(pooled: bool) -> None:
            # the queued job and the fallback below never both answer
            if claimed.acquire(blocking=False):
                self.host._answer_speak_synth(message, client, ticket, pooled, order)

        with self._synths_lock:
            queued = self._answers_pending < SYNTH_ANSWER_MAX_PENDING
            if queued:
                self._answers_pending += 1
                if self._answer_pool is None:
                    self._answer_pool = ThreadPoolExecutor(
                        max_workers=SYNTH_ANSWER_WORKERS, thread_name_prefix="tts-answer")
                pool = self._answer_pool
        if queued:
            try:
                pool.submit(answer, True)
                return
            except Exception as e:  # no answer thread: answer here
                LOG.warning(f"speak:synth answer thread unavailable: {e}")
                if not claimed.acquire(blocking=False):
                    return  # queued after all, and already taken
                with self._synths_lock:
                    self._answers_pending -= 1
                self.host._answer_speak_synth(message, client, ticket, False, order)
                return
        LOG.warning("speak:synth answers queue full, answering on the bus thread")
        answer(False)

    def _answer_speak_synth(self, message: Message, client: HiveMindClientConnection,
                            ticket: int, pooled: bool, order: Optional[int] = None) -> None:
        """Synthesise (or take the shared synthesis of) a ``speak:synth``
        sentence and hand it to ``_deliver_answer()``, which sends it in the
        client's order. The thread never waits for the client's earlier
        answers.

        Args:
            message: The client's ``speak:synth``.
            client: The requesting connection.
            ticket: The request's place in the client's order.
            pooled: True on an answer thread (counted in ``_answers_pending``).
            order: The request's place among syntheses (``SynthGate``).
        """
        self._ensure_synth_state()
        payload = None
        try:
            lang = get_message_lang(message)
            message.data["utterance"], context = self.host.transform_dialogs(message.data["utterance"], lang)
            bin_data, wav = self._read_tts(message, order)
            metadata = {"lang": lang,
                        "file_name": wav.split("/")[-1],
                        "utterance": message.data["utterance"]}
            metadata.update(context)
            payload = HiveMessage(HiveMessageType.BINARY,
                                  payload=bin_data,
                                  metadata=metadata,
                                  bin_type=HiveMindBinaryPayloadType.TTS_AUDIO)
        except Exception as e:
            LOG.exception(f"speak:synth for {client.peer} failed: {e}")
        finally:
            self._synth_gate.release(order)
            try:
                self._deliver_answer(client, ticket, payload)
            finally:
                if pooled:
                    with self._synths_lock:
                        self._answers_pending -= 1

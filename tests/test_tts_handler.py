"""``TTSHandler`` used on its own, with a small host, and through the protocol's delegates."""
import threading
from types import SimpleNamespace
from typing import Any, Dict, Optional, Tuple
from unittest.mock import MagicMock

from hivemind_bus_client.message import HiveMessageType

from hivemind_audio_binary_protocol.protocol import AudioBinaryProtocol
from hivemind_audio_binary_protocol.tts_handler import SharedSynth, SynthGate, TTSHandler
from tests.test_tts_prefetch import (CountingTTS, Client, PEER, SENTENCE, board_synth, cache_dir,  # noqa: F401
                                     make_protocol, reply_speak, wait_for)


class Host:
    """The few things a ``TTSHandler`` asks of its protocol."""

    def __init__(self, tts: CountingTTS, client: Client, config: Optional[dict] = None) -> None:
        self.plugins = SimpleNamespace(tts=tts)
        self.config = config or {}
        self.hm_protocol = SimpleNamespace(clients={client.peer: client})
        self.answered: list = []
        self.handler: Optional[TTSHandler] = None

    def transform_dialogs(self, utterance: str, lang: str) -> Tuple[str, Dict[str, Any]]:
        return utterance, {}

    def transform_tts_audio(self, wav: str) -> str:
        return wav

    def _answer_speak_synth(self, *args: Any, **kwargs: Any) -> None:
        self.answered.append(args)
        self.handler._answer_speak_synth(*args, **kwargs)


def handler_for(tts: CountingTTS, client: Client) -> Tuple[TTSHandler, Host]:
    host = Host(tts, client)
    handler = host.handler = TTSHandler(host)
    return handler, host


def test_prefetch_then_get_tts_runs_the_engine_once(cache_dir: str) -> None:  # noqa: F811
    tts = CountingTTS(cache_dir)
    client = Client()
    handler, _ = handler_for(tts, client)
    tts.gate.clear()
    handler.handle_speak_prefetch(reply_speak())
    wait_for(lambda: tts.calls)  # running, held open
    path = []
    asker = threading.Thread(target=lambda: path.append(handler.get_tts(board_synth(client))))
    asker.start()
    asker.join(0.2)
    assert asker.is_alive()  # it joined the running synthesis
    tts.gate.set()
    asker.join(10)
    assert path and len(tts.calls) == 1
    wait_for(lambda: handler._prefetch_pending == 0)


def test_prefetch_ignores_a_client_that_cannot_ask_for_audio(cache_dir: str) -> None:  # noqa: F811
    tts = CountingTTS(cache_dir)
    handler, _ = handler_for(tts, Client(allowed=("recognizer_loop:utterance",)))
    handler.handle_speak_prefetch(reply_speak())
    assert not tts.calls and handler._prefetch_pending == 0


def test_speak_synth_is_answered_with_the_audio_through_the_hosts_answer_seam(cache_dir: str) -> None:  # noqa: F811
    tts = CountingTTS(cache_dir)
    client = Client()
    handler, host = handler_for(tts, client)
    handler.handle_speak_synth(board_synth(client))
    wait_for(lambda: client.sent)
    assert len(host.answered) == 1  # the answer thread went through the host
    assert client.sent[0].msg_type == HiveMessageType.BINARY
    assert len(tts.calls) == 1


def test_state_is_created_once_and_holds_a_gate_and_empty_tables(cache_dir: str) -> None:  # noqa: F811
    handler, _ = handler_for(CountingTTS(cache_dir), Client())
    handler._ensure_synth_state()
    gate = handler._synth_gate
    handler._ensure_synth_state()
    assert handler._synth_gate is gate and isinstance(gate, SynthGate)
    assert handler._synths == {} and handler._synth_turns == {} and handler._prefetch_pending == 0
    assert SharedSynth().done.is_set() is False


def test_protocol_delegates_to_its_handler_and_exposes_its_state(cache_dir: str) -> None:  # noqa: F811
    tts = CountingTTS(cache_dir)
    client = Client()
    proto = make_protocol(tts, [client])
    assert isinstance(proto.tts_handler, TTSHandler) and proto.tts_handler is proto.tts_handler
    assert proto._synths is proto.tts_handler._synths
    marker = MagicMock()
    proto._answer_pool = marker
    assert proto.tts_handler._answer_pool is marker
    proto._answer_pool = None
    proto.tts_handler.handle_speak_prefetch(reply_speak())
    wait_for(lambda: tts.calls and proto._prefetch_pending == 0)
    assert isinstance(proto, AudioBinaryProtocol)

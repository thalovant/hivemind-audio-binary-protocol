# FAQ

## Why is there a Thalovant fork of the audio binary protocol?

To ship the TTS prefetch and the latency fixes to Thalovant hubs before upstream releases them. This branch,
`2.2.3a2+thalovant.2`, is upstream 2.2.3a2 plus #74 (`feat/tts-prefetch`, three commits) and #75
(`perf/stt-off-transport-thread`). The wheel built from it is vendored by hivemind-runtime-image.

## Which clients get their replies synthesised ahead?

A connected client named in the reply's destination whose `allowed_types` include `speak:synth`
(`AudioBinaryProtocol._synth_clients`). A phone or web chat without `speak:synth` costs nothing.

## Can a prefetch and the client's own `speak:synth` both call the TTS server?

No, for the same voice and sentence: `_synth_shared` keys every synthesis by the TTS cache identity (voice and
sentence hash), and the second caller waits for the first. A failed shared synthesis is redone. A request still
waiting after `tts_join_timeout` synthesises into a temporary file of its own (`_synth_private`), never into
the cache file the running synthesis is writing.

## Which language does the prefetch use?

The ones the client's `speak:synth` will get: the connection's session language (`client.sess`), or the two
languages its last `speak:synth` resolved to (`_synth_message_for`, `_remember_synth_lang`). One is the TTS
voice's (`TTS._get_ctxt`, from the session); the other is the dialog transformers' (`get_message_lang`, from
`data.lang`, else the session). The reply's own `data.lang` is not used.

## Can the board play a reply's sentences out of order?

Not from this plugin: `handle_speak_synth` gives each request a ticket on the agent bus thread, in arrival order,
and `_deliver_answer` sends an answer only after the client's earlier ones. A ready answer waits parked, without
holding a thread; an answer still owed `tts_join_timeout` after it was asked lets the next ones go. The board does not
read the WAV metadata (it is often compressed), so it relies on that order.

## Does a sentence being synthesised hold up the hub?

No. hivemind-ovos-agent-plugin calls bus handlers one at a time, on the thread that forwards every bus message to
the clients. The synthesis therefore runs on the answer pool, never on that thread. The binary STT (board
questions, `STT_AUDIO_TRANSCRIBE`) runs on the plugin's STT thread, never on the websocket IO loop that reads and
writes every connection.

## What does a board get when the hub's STT fails?

`recognizer_loop:transcribe.response` with `"transcriptions": []` and `"error": "stt_failed"`. Before
`thalovant.2`, the exception reached hivemind-core, which closed the connection with 1011, and the board
reconnected (about 2 s).

## Why are a reply's sentences synthesised one at a time?

phoonnx uses every core for one sentence. Two at once each took about twice as long, so the first sentence, the one
the user waits for, came later. In a local timing with a processor-sharing stub (sentences of 0.40/0.20/0.30 s), the
first sentence was sent at 758 ms with no limit and at 403 ms with one at a time. `SynthGate` runs the lowest order
(the earliest sentence asked or prefetched) first, and waits up to 0.2 s for an earlier sentence whose thread is
slower to arrive. `tts_synth_concurrency` raises the limit.

## Can the hub answer before the Mini has confirmed the question?

Only for intents an operator lists (`early_skill_allow`), and only with `early_skill` on. The hub probes the intent
with `intent.service.intent.get`, starts a listed read-only intent when the words exist, and holds every message it
produces until the Mini's own question arrives with the same words and context; then it sends them under the Mini's
request ids. A different question, or none within `early_skill_ttl_ms`, drops the answer. See
[docs/early_skill.md](docs/early_skill.md) (`EarlyTurns`).

## Why does a timer never start early?

It is not on the allow list, and nothing is allowed by default. A handler with a side effect (timers, alarms, home
control, lists, purchases, media) would run even if the Mini then discarded the words. The probe never runs a
handler, so an intent that is not listed waits for the Mini's question as before (`stats["not_allowed"]`).

## Why is the first question after a reconnect never early?

The early run copies the context (place, region, units, session) of the Mini's previous question. A connection that
has not asked yet has none, and a guess at the place could give another town's weather (`stats["no_context"]`).

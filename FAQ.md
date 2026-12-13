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
and `_answer_speak_synth` sends only after the client's earlier answers (`_wait_synth_turn`). The board does not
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

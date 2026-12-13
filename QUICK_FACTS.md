# Quick Facts

| Field | Value |
| --- | --- |
| Package | `hivemind-audio-binary-protocol` |
| Version (this branch) | `2.2.3a2+thalovant.2` (`hivemind_audio_binary_protocol/version.py`, `VERSION_LOCAL`) |
| Deployed | `2.2.3a2+thalovant.1` (hivemind-listener `core-5.3.10a1-20261212-r3`). `thalovant.2` (tag on `d439673`) is vendored by thalovant/hivemind-runtime-image#52 for `core-5.3.10a1-20261213-r4`; not rolled |
| Upstream | JarbasHiveMind/hivemind-audio-binary-protocol, branch `dev` (2.2.3a2); our PRs #74 (`feat/tts-prefetch`) and #75 (`perf/stt-off-transport-thread`) |
| Entry point | `hivemind.binary.protocol`: `hivemind-audio-binary-protocol-plugin` = `hivemind_audio_binary_protocol.protocol:AudioBinaryProtocol` |
| TTS prefetch | `handle_speak_prefetch` (on `speak` and `ovos.utterance.speak`), `_synth_shared` (one synthesis per TTS cache key, `SharedSynth`), `_synth_private` (a request's own file after `tts_join_timeout`) |
| `speak:synth` answers | `handle_speak_synth` takes the request's place on the agent bus thread; `_answer_speak_synth` runs on a pool (`SYNTH_ANSWER_WORKERS` 4, `SYNTH_ANSWER_MAX_PENDING` 64); per-client order via `SynthTurns` and `_deliver_answer` (a ready answer is parked, its thread freed) |
| Synthesis order | `SynthGate`: one synthesis at a time (`SYNTH_CONCURRENCY` 1), the lowest order first, so a reply's first sentence is never slowed by its later ones |
| Binary STT | `handle_stt_transcribe_request` and `handle_stt_handle_request` check the format on the transport thread; the STT runs on `SerialWorker` (one thread, `STT_MAX_PENDING` 8) |
| Config keys added | `tts_prefetch` (true), `tts_prefetch_workers` (2), `tts_synth_concurrency` (1), `tts_join_timeout` (30 s), `tts_result_ttl` (60 s) |
| Tests | `tests/test_tts_prefetch.py` (33), `tests/test_stt_off_transport.py` (4), whole suite 63 |
| Consumer | thalovant/hivemind-runtime-image `wheels/` and `private-wheels.txt` |

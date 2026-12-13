# Quick Facts

| Field | Value |
| --- | --- |
| Package | `hivemind-audio-binary-protocol` |
| Version (this branch) | `2.2.3a2+thalovant.1` (`hivemind_audio_binary_protocol/version.py`, `VERSION_LOCAL`) |
| Upstream | JarbasHiveMind/hivemind-audio-binary-protocol, branch `dev` (2.2.3a2) |
| Entry point | `hivemind.binary.protocol`: `hivemind-audio-binary-protocol-plugin` = `hivemind_audio_binary_protocol.protocol:AudioBinaryProtocol` |
| Thalovant change | TTS prefetch: `AudioBinaryProtocol.handle_speak_prefetch` (on `speak` and `ovos.utterance.speak`), `_synth_shared` (one synthesis per TTS cache key), `SharedSynth` |
| Config keys added | `tts_prefetch` (true), `tts_prefetch_workers` (2), `tts_join_timeout` (30 s), `tts_result_ttl` (60 s) |
| Tests | `tests/test_tts_prefetch.py` (15), whole suite 41 |
| Consumer | thalovant/hivemind-runtime-image `wheels/` and `private-wheels.txt` |

# Quick Facts

| Field | Value |
| --- | --- |
| Package | `hivemind-audio-binary-protocol` |
| Version (this branch) | `2.2.3a2+thalovant.3` (`hivemind_audio_binary_protocol/version.py`, `VERSION_LOCAL`) |
| Deployed | `2.2.3a2+thalovant.1` (hivemind-listener `core-5.3.10a1-20261212-r3`). `thalovant.2` (tag on `d439673`) was vendored by thalovant/hivemind-runtime-image#52, whose release `core-5.3.10a1-20261213-r4` failed its gate (no image); `thalovant.3` replaces it; not rolled |
| Upstream | JarbasHiveMind/hivemind-audio-binary-protocol, branch `dev` (2.2.3a2); our PRs #74 (`feat/tts-prefetch`) and #75 (`perf/stt-off-transport-thread`) |
| Entry point | `hivemind.binary.protocol`: `hivemind-audio-binary-protocol-plugin` = `hivemind_audio_binary_protocol.protocol:AudioBinaryProtocol` |
| TTS prefetch | `handle_speak_prefetch` (on `speak` and `ovos.utterance.speak`), `_synth_shared` (one synthesis per TTS cache key, `SharedSynth`), `_synth_private` (a request's own file after `tts_join_timeout`) |
| `speak:synth` answers | `handle_speak_synth` takes the request's place on the agent bus thread; `_answer_speak_synth` runs on a pool (`SYNTH_ANSWER_WORKERS` 4, `SYNTH_ANSWER_MAX_PENDING` 64); per-client order via `SynthTurns` and `_deliver_answer` (a ready answer is parked, its thread freed) |
| Synthesis order | `SynthGate`: one synthesis at a time (`SYNTH_CONCURRENCY` 1), the lowest place first; places are reserved on the bus thread (`reserve`), and a free slot waits up to `SYNTH_ORDER_GRACE` (0.2 s) for a lower place on its way |
| Binary STT | `handle_stt_transcribe_request` and `handle_stt_handle_request` check the format on the transport thread; the STT runs on `SerialWorker` (one thread, `STT_MAX_PENDING` 8) |
| Incremental STT | `stt_incremental` (off): `incremental.py` `IncrementalSTT` (speculative transcription when the upload's audio goes quiet), `QuietTracker`, `parse_stream_header`, `install_tap` (wraps `HiveMindClientConnection.decode`); used by `_take_speculation` / `_transcription_of`; own pool `stt-spec` (2 threads), not `SerialWorker`, not `SynthGate` |
| Config keys added | `tts_prefetch` (true), `tts_prefetch_workers` (2), `tts_synth_concurrency` (1), `tts_join_timeout` (30 s), `tts_result_ttl` (60 s), `stt_incremental` (false), `stt_incremental_quiet_ms` (140), `stt_incremental_max_speculations` (2), `stt_incremental_max_tail_ms` (500), `stt_incremental_min_audio_ms` (1000), `stt_incremental_langs` (cs da de en fr sl uk; `*` for all), `stt_incremental_wait_ms` (2500), `stt_incremental_slow_ms` (1200), `stt_incremental_cooldown_s` (30), `stt_incremental_max_pending` (4); env `HIVEMIND_AUDIO_STT_INCREMENTAL`, `HIVEMIND_AUDIO_STT_INCREMENTAL_LANGS` |
| Early skill (branch `feat/early-skill`) | `hivemind_audio_binary_protocol/early.py`: `EarlyTurns` (`start`, `adopt`, `intercept`), config `early_skill` (off), `early_skill_allow` (none), `early_skill_ttl_ms` (4000), `early_skill_probe_ms` (500), `early_skill_wake_words`; env `HIVEMIND_AUDIO_EARLY_SKILL*`. Wraps `HiveMindClientConnection.send` and the hub's `handle_inject_agent_msg` | 
| Tests | `tests/test_tts_prefetch.py` (37), `tests/test_stt_off_transport.py` (4), `tests/test_stt_incremental.py`, `tests/test_early_skill.py`, `tests/e2e/test_early_skill.py` |
| Consumer | thalovant/hivemind-runtime-image `wheels/` and `private-wheels.txt` |

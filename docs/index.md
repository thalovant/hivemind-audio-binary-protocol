# hivemind-audio-binary-protocol (Thalovant fork)

The audio binary protocol plugin for HiveMind-core: a hub hears a thin satellite's audio (STT), and speaks to it
(TTS), over HiveMind binary frames. This fork carries Thalovant's builds, tagged `<upstream>+thalovant.N`, which
thalovant/hivemind-runtime-image vendors ([hivemind-runtime-image: docs/hub-audio.md]).

- [Audio flow](audio_flow.md): the three streaming modes, the STT thread (`SerialWorker` of `ASRHandler`),
  `AudioBinaryProtocol.handle_speak_synth` and its answer pool (`_answer_speak_synth`, `SynthTurns`), and the TTS
  prefetch (`handle_speak_prefetch`, `_synth_shared`, `_synth_private`, `SharedSynth`).
- Incremental STT (`stt_incremental`, off by default): see [Audio flow](audio_flow.md), `IncrementalSTT` in
  `hivemind_audio_binary_protocol/incremental.py`.
- [Configuration](configuration.md): the `binary_protocol` block, including `stt_incremental`, `tts_prefetch`,
  `tts_prefetch_workers`, `tts_join_timeout` and `tts_result_ttl`.
- [Early skill](early_skill.md): `early_skill`, a read-only answer started when the words exist and held for the
  satellite's question (`EarlyTurns`); off by default, nothing allowed by default.
- [Release on complete](release.md): `release_on_complete`, a `"complete"` flag on the transcription answer when the
  words read as a finished request (`completeness.is_complete`, `ReleasePolicy`); off by default; measurements of how
  often it fires on a question cut at a pause.
- [Operations](operations.md): choosing plugins, satellites, access keys.
- [Quick facts](../QUICK_FACTS.md), [FAQ](../FAQ.md), [Audit](../AUDIT.md), [Suggestions](../SUGGESTIONS.md),
  [Maintenance report](../MAINTENANCE_REPORT.md).

# Audit

## Incremental STT (`stt_incremental`, off by default)

Tests: `tests/test_stt_incremental.py` 40 passed.

| Finding | Evidence |
| --- | --- |
| Known limit: the partial upload is read from `NoiseTransport._reasm`, a private attribute of hivemind-bus-client, through a class-level wrapper on `HiveMindClientConnection.decode`. A bus-client change of that attribute silently turns the feature into a no-op (every upload is transcribed whole; the tap logs its failure once) | `incremental.py` `_tapped_decode`, `IncrementalSTT.on_partial`; `tests/test_stt_incremental.py::test_a_tap_failure_never_fails_the_connection` |
| Known limit: the speculative text can differ from the one-shot text. On about 43% of accepted turns it differs (a full stop, `10` against `ten`, one word) because parakeet's output depends on how much quiet follows the speech. Pooled word error rate over the 15 covered languages: -0.2 points (95% interval -1.1 to +0.7); uk +1.6, et +2.5, sv +1.1 on 120 turns each, intervals include zero. No per-language gate of 1 point can be shown at these sample sizes | measurement tables in the PR; `IncrementalSTT.take`, `_only_quiet_follows` |
| Known limit: each speculation is an extra request to the recogniser (about 1.2 per turn, at most 2 per upload and 4 pending hub-wide). On a shared GPU server this raises its load | `DEFAULT_MAX_SPECULATIONS`, `MAX_PENDING_SPECULATIONS` |
| Known limit: off when `audio_transformers` are configured, because the speculation would skip them | `AudioBinaryProtocol._start_incremental` |
| Known limit: only `STT_AUDIO_TRANSCRIBE` / `STT_AUDIO_HANDLE` at 16 kHz, 2 bytes per sample are followed; anything else is transcribed whole | `parse_stream_header`, `IncrementalSTT.on_partial` |
| Known limit: the counters (`IncrementalSTT.stats`) live in memory only; nothing logs them per turn except the "used the transcription started N ms before" line | `IncrementalSTT.stats`, `AudioBinaryProtocol._transcription_of` |
| Known limit: the Slovenian script flip of the recogniser (Cyrillic on 6 of 10 one-shot clips) is not fixed; a speculation flips script either way about as often as one-shot does | measurement in the PR |

## 2.2.3a2+thalovant.3 (2026-12-13)

Tests: `pytest tests` 67 passed, three runs in a row (`tests/test_tts_prefetch.py` 37, `tests/test_stt_off_transport.py` 4).

| Finding | Evidence |
| --- | --- |
| Open: the hub sends a TTS WAV as Noise chunks of 65000 bytes (hivemind-bus-client `noise.py`, `CHUNK_SIZE`). The board can play nothing until the whole first chunk has arrived and been decrypted. That chunk holds 1.47 s of 22.05 kHz audio, so a typical sentence arrives whole before any of it plays | `NoiseTransport.send_message` in hivemind-bus-client; board `main/link.c` marker 3 handling |
| Open: the WAV metadata (`utterance`, `lang`, `file_name`) is zlib-compressed whenever that is shorter (hivemind-bus-client `get_bitstring`, `compressed=None`). The board cannot read compressed metadata, so it matches audio to sentences by order only | `serialization.get_bitstring`; board `main/voice.c` `owed_replies` |
| Open: `speak:b64_audio` still synthesises on the agent bus thread | `AudioBinaryProtocol.handle_speak_b64` |
| Open: on the first `RAW_AUDIO` frame of a connection, `add_listener` loads the wake word model on the transport thread. Thalovant boards do not use `RAW_AUDIO` | `AudioBinaryProtocol.add_listener` |
| Known limit: a client whose `speak:synth` text differs from the reply (truncated or rewritten) gets no benefit from the prefetch, and the sentence is synthesised twice | `_synth_key` (sentence hash) |
| Known limit: when an earlier sentence's thread reaches `SynthGate` more than `SYNTH_ORDER_GRACE` (0.2 s) after a later one's, the later one goes first | `SynthGate.turn`; `tests/test_tts_prefetch.py::test_the_synth_gate_waits_for_a_missing_place_only_briefly` |
| Known limit: one synthesis runs at a time (`SynthGate`, `tts_synth_concurrency` 1). Two clients speaking at once wait for each other's sentences; raise the key on a hub with spare cores | `SynthGate.turn`, `_synth_owned`, `_synth_private` |
| Known limit: the languages learned per client (`_synth_langs`) are kept for at most 256 peers and are not cleared on disconnect | `_remember_synth_lang` |
| Pre-existing: with TTS transformers configured, `transform_tts_audio` copies the WAV to a `NamedTemporaryFile(delete=False)` that nothing deletes, one per sentence. This was not checked on a hub | `AudioBinaryProtocol.transform_tts_audio` |
| Pre-existing: `ruff` F821 on `AudioReceiverProtocol`, an undefined name in a type hint | `protocol.py`, `AudioBinaryProtocol.hm_protocol` annotation |

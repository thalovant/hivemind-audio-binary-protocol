# Audit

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

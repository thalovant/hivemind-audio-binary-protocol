# Audit

## TTS prefetch (2026-12-12, tag 2.2.3a2+thalovant.1)

Tests: `pytest tests` 41 passed on 2026-12-12 (`tests/test_tts_prefetch.py` 15; 9 fail with the source reverted).

| Finding | Evidence |
| --- | --- |
| Known limit: `handle_speak_synth` runs on the agent bus thread; a request that joins a running synthesis holds that thread while it waits (it ran the whole synthesis there before) | `AudioBinaryProtocol.handle_speak_synth`; hivemind-ovos-agent-plugin `EventEmitter` is synchronous |
| Known limit: a client whose `speak:synth` text differs from the reply (truncated, rewritten) gets no benefit and the sentence is synthesised twice | `_synth_key` (sentence hash); `tests/test_tts_prefetch.py::test_speak_is_synthesised_ahead_and_the_request_takes_it` |
| Known limit: the language learned per client (`_synth_langs`) is kept for at most 256 peers and never cleared on disconnect | `_remember_synth_lang` |
| Pre-existing: `ruff` F821 on `AudioReceiverProtocol` (an undefined name in a type hint) | `protocol.py` `AudioBinaryProtocol.hm_protocol` annotation |

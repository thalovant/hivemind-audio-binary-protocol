# Audit

## Release on complete (`release_on_complete`, off by default)

After integration on 2026-12-16, all 266 tests passed, including 59 completeness cases. Original tests: `pytest tests` 225 passed with hivemind-bus-client 1.3.1a1 (170 before, 55 new in `tests/test_completeness.py`); the shared test venvs with bus-client 1.2.12a1 fail 49 older tests the same way before and after this change. Measurement: made-up speech through parakeet, `docs/release.md`.

| Finding | Evidence |
| --- | --- |
| Known limit: the text rule releases about 43 % of the pauses inside a question (11 languages, clean made-up speech). Most are a first half that is a request in itself; a text rule cannot tell. A satellite that acts on the flag starts a skill on part of a question about 2 % of turns (3 of 63 logged turns had a pause of 300 to 600 ms), and drops the reply when the person goes on | `completeness.is_complete`; `tests/test_completeness.py::test_what_the_rule_cannot_know`; `docs/release.md` |
| Known limit: `release_min_confidence` has no effect until the STT server reports a confidence; the plugin's is 1.0 for every answer. The end-of-sentence probability that would work (0.85 brings the false releases under 0.5 % of turns) has a different scale per language and voice | `ReleasePolicy.check`; `tests/test_completeness.py::test_confidence_gate`; `docs/release.md`, "The rule against the others" |
| Known limit: the stop-lists are written from grammar, not read by native speakers, and checked on made-up speech only; Thai has no list and is never released; ar az ca fa gl he id ja ko tr vi zh are outside parakeet's 25 languages and untested (so `release_langs` defaults to the 11 measured languages, `MEASURED_LANGS`) | `completeness.STOPWORDS`, `supported`; `docs/release.md`, per language |
| Spanish, Italian, Portuguese, Catalan, Galician and Dutch lists leave out the copula and demonstratives on purpose ("qué hora es", "che ore sono", "hoe laat is het" end with them); a request cut after "cuál es" is released | `completeness._STOP`; the first run of `tests/test_completeness.py` failed on them |
| No new network or file access; logs carry reason codes and counts, never the words | `ASRHandler.release_counts`, `Verdict.reason` |

## Incremental STT (`stt_incremental`, off by default)

Tests: `pytest tests` 129 passed (`tests/test_stt_incremental.py` 62).

| Finding | Evidence |
| --- | --- |
| Known limit: the partial upload is read from `NoiseTransport._reasm`, a private attribute of hivemind-bus-client, through a class-level wrapper on `HiveMindClientConnection.decode`. A bus-client change of that attribute silently turns the feature into a no-op (every upload is transcribed whole; the tap logs its failure once) | `incremental.py` `_tapped_decode`, `IncrementalSTT.on_partial`; `tests/test_stt_incremental.py::test_a_tap_failure_never_fails_the_connection` |
| Known limit: the speculative text can differ from the one-shot text. On about 41% of accepted turns it differs (a full stop, `10` against `ten`, one word) because parakeet's output depends on how much quiet follows the speech. Over 1800 made-up turns (15 languages, 40 sentences each, 3 noise conditions, 3 speaker factors) the word error rate changed by -0.4 points (95% interval -0.9 to 0.0). Per language, with 120 turns each: cs, da, de, en, fr, sl, uk have an upper bound of +1.0 or less (`PROVEN_LANGS`); es +0.4 [-0.4, +1.4], it 0.0 [-1.3, +1.0], nl -0.1 [-1.8, +1.8], pl +0.4 [-0.5, +1.4], pt -0.3 [-1.8, +1.0], ru +0.95 [0.0, +2.1], sv +0.2 [-1.9, +2.3], et 0.0 [-3.3, +3.5] are not proven. et, sv, nl, da and sl are languages where parakeet's own error rate is 30 to 90%, so the comparison says little | measurement in the PR; `IncrementalSTT.take`, `_only_quiet_follows`, `PROVEN_LANGS`
| Known limit: a speculation that is thrown away is an extra request to the recogniser: 0.51 extra requests per turn over all conditions with the defaults (0.13 clean, 0.55 babble, 0.86 pink noise at 5 dB), about 1.3 times the audio seconds decoded. A hub whose recogniser is above about 65% utilisation would queue (queue model in the PR). The guards are `stt_incremental_slow_ms`, `stt_incremental_cooldown_s`, `stt_incremental_max_pending` and `stt_incremental_wait_ms` | `IncrementalSTT._run`, `_maybe_speculate`, `result`; `tests/test_stt_incremental.py::test_a_slow_recogniser_switches_speculations_off_for_a_while`
| Known limit: off when `audio_transformers` are configured, because the speculation would skip them | `ASRHandler.start_incremental` |
| Known limit: only `STT_AUDIO_TRANSCRIBE` / `STT_AUDIO_HANDLE` at 16 kHz, 2 bytes per sample are followed; anything else is transcribed whole | `parse_stream_header`, `IncrementalSTT.on_partial` |
| Known limit: the counters (`IncrementalSTT.stats`) live in memory and are written to the log every 50 uploads (counts only); a per-turn line says how many ms before the end a speculation started | `IncrementalSTT.stats`, `ASRHandler.transcription_of` |
| Known limit: parakeet returns nothing for about 1% of the prefixes it is given (14 of about 1330 accepted); `ASRHandler.transcription_of` transcribes those whole (`empty`) | `ASRHandler.transcription_of`; `tests/test_stt_incremental.py::test_a_speculation_that_hears_nothing_is_replaced_by_the_whole_transcription`
| Known limit: the Slovenian script flip of the recogniser (Cyrillic on 6 of 10 one-shot clips) is not fixed; a speculation flips script either way about as often as one-shot does | measurement in the PR |

## 2.2.3a2+thalovant.3 (2026-12-13)

Tests: `pytest tests` 67 passed, three runs in a row (`tests/test_tts_prefetch.py` 37, `tests/test_stt_off_transport.py` 4).

| Finding | Evidence |
| --- | --- |
| Addressed outside this repo: the hub sent a TTS WAV as Noise chunks of 65000 bytes. hivemind-websocket-client#333 starts a large binary message at 8192 bytes and doubles to 65000; the runtime image vendors it as hivemind-bus-client `1.2.12a1+thalovant.1`. Not yet measured on a board | `NoiseTransport.send_message`, `FIRST_CHUNK_SIZE` in hivemind-bus-client; `hivemind_core.protocol.HiveMindClientConnection.send` calls it with the default |
| Open: the WAV metadata (`utterance`, `lang`, `file_name`) is zlib-compressed whenever that is shorter (hivemind-bus-client `get_bitstring`, `compressed=None`). The board cannot read compressed metadata, so it matches audio to sentences by order only | `serialization.get_bitstring`; board `main/voice.c` `owed_replies` |
| Open: `speak:b64_audio` still synthesises on the agent bus thread | `AudioBinaryProtocol.handle_speak_b64` |
| Open: on the first `RAW_AUDIO` frame of a connection, `add_listener` loads the wake word model on the transport thread. Thalovant boards do not use `RAW_AUDIO` | `AudioBinaryProtocol.add_listener` |
| Known limit: a client whose `speak:synth` text differs from the reply (truncated or rewritten) gets no benefit from the prefetch, and the sentence is synthesised twice | `_synth_key` (sentence hash) |
| Known limit: when an earlier sentence's thread reaches `SynthGate` more than `SYNTH_ORDER_GRACE` (0.2 s) after a later one's, the later one goes first | `SynthGate.turn`; `tests/test_tts_prefetch.py::test_the_synth_gate_waits_for_a_missing_place_only_briefly` |
| Known limit: one synthesis runs at a time (`SynthGate`, `tts_synth_concurrency` 1). Two clients speaking at once wait for each other's sentences; raise the key on a hub with spare cores | `SynthGate.turn`, `TTSHandler._synth_owned`, `TTSHandler._synth_private` |
| Known limit: the languages learned per client (`_synth_langs`) are kept for at most 256 peers and are not cleared on disconnect | `_remember_synth_lang` |
| Pre-existing: with TTS transformers configured, `transform_tts_audio` copies the WAV to a `NamedTemporaryFile(delete=False)` that nothing deletes, one per sentence. This was not checked on a hub | `AudioBinaryProtocol.transform_tts_audio` |
| Pre-existing: `ruff` F821 on `AudioReceiverProtocol`, an undefined name in a type hint | `protocol.py`, `AudioBinaryProtocol.hm_protocol` annotation |

## `feat/early-skill` (2026-12-15)

Tests: `pytest tests` 109 passed (`tests/test_early_skill.py` 26, `tests/e2e/test_early_skill.py` 16). Each safety test was checked against a mutation of `early.py` (hold removed, allow list ignored, fingerprint ignored): the mutated code fails them.

| Finding | Evidence |
| --- | --- |
| Open: the probe and the early injection are two matches; a session change between them could start another intent than the one allowed (window tens of ms) | `EarlyTurns._probe`, `EarlyTurns._run`; [docs/early_skill.md](docs/early_skill.md#residual-risks) |
| Open: a dropped run leaves ovos-core's session as the intent left it | same |
| Open: the quota policy counts the early injection; a dropped question asked again counts twice | `EarlyTurns._run` calls the hub's own injection, so `policy_chain.review` runs |
| Known limit: relies on hivemind-core internals: `HiveMindClientConnection.send`, `handle_inject_agent_msg`, `_install_client_session`, `get_bus`. A rename makes the probe fail, which falls back to the satellite's own question (`stats["probe_failed"]`) | `EarlyTurns._probe`, `EarlyTurns.ensure_installed` |
| Known limit: the allow list is a judgement of each skill's handler, read on 2026-12-15 | [docs/early_skill.md](docs/early_skill.md#which-intents-may-be-listed) |
| Known limit: a satellite that changes a per-turn field in its question's context (a timestamp, say) never matches its early run: it loses the saving, nothing else | `fingerprint` |

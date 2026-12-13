# Maintenance Report

## 2026-12-12: TTS prefetch, tag `2.2.3a2+thalovant.1`

- **Why:** a Thalovant Mini asks for each reply sentence's audio with `speak:synth` one network round trip after the hub forwarded the sentence; synthesis (phoonnx, 0.34 to 0.6 s) only started then. On montreal-hub, `speak` received to WAV received: median 0.58 s (0.43 to 0.85 s, 14 turns).
- **What:** `feat/tts-prefetch` (commit `f1be0cf`): `handle_speak_prefetch` on `speak` and `ovos.utterance.speak`, `_synth_clients`, `_synth_message_for`, `_remember_synth_lang`, `_synth_shared` with `SharedSynth`; `get_tts` goes through `_synth_shared`. Docs: README, `docs/audio_flow.md`, `docs/configuration.md`. Branch `thalovant/2.2.3a2-prefetch` adds `VERSION_LOCAL = "thalovant.1"` and these files.
- **Verification:** `pytest tests` 41 passed; 9 of the 15 new tests fail with the source reverted; mutation of the session-language choice fails 5. Wheel sha256 `6ea8148bb4732ebe88a22548ca97c0031afe761089e2d48d6be8092a93c28640`, vendored by thalovant/hivemind-runtime-image#50.
- **Deployed:** in hivemind-listener `core-5.3.10a1-20261212-r3` on montreal-hub (gitops-manifests#87). `speak` to WAV median 0.58 s -> 0.37 s (probe, new sentences); with the request sent 1.2 s late the WAV comes back in 0.08 s, so the sentence was ready.
- **Upstream:** opening the draft PR to JarbasHiveMind/hivemind-audio-binary-protocol `dev` from `thalovant:feat/tts-prefetch` was refused by the agent's permission check; a person opens it.
- **Transparency Report:** AI model Claude Opus 5.5 (`claude-opus-5-5`) in Claude Code. Actions: wrote the change, its tests and docs, built the wheel, wrote these files. Oversight: the owner's "fix all" for the hub latency items (2026-12-12); no human review of the code.

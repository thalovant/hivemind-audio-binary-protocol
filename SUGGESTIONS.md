# Suggestions

| Problem | Proposed solution | Impact |
| --- | --- | --- |
| `handle_speak_synth` blocks the agent bus thread for a synthesis | Answer on a small pool with a per-peer order (each WAV sent after the previous one for that peer) | Other clients' traffic and later sentences are not held behind a synthesis; medium |
| The fork must be rebased for each upstream release | Get `feat/tts-prefetch` reviewed and merged upstream, then drop the fork's local version | One build less to maintain; small |

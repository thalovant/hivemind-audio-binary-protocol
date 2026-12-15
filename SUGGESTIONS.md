# Suggestions

| Problem | Proposed solution | Impact |
| --- | --- | --- |
| Done elsewhere: the first Noise chunk of a large BINARY message starts at 8192 bytes and doubles up to 65000 (hivemind-websocket-client#333, vendored by the runtime image as hivemind-bus-client `1.2.12a1+thalovant.1`). 8192 bytes hold 0.18 s of 22.05 kHz audio, enough for the board's 125 ms start lead | Keep the first chunk at least the binary header, the metadata (the sentence is in it) and the WAV header plus 5.5 KB of audio; a sentence over about 2 KB would push the audio out of the first chunk | Measure on a board once the image is rolled |
| The hub answers a read-only question only after the satellite has confirmed it | `early_skill` ([docs/early_skill.md](docs/early_skill.md)) | 60 to 110 ms on listed turns; needs a canary |
| A listed intent's reply is held in memory per connection | Count `EarlyTurns.stats` in the hub's metrics (adopted, mismatch, expired) so a canary can read the hit rate | Shows whether the allow list pays |
| The hub sends phoonnx's 22.05 kHz WAV, and the board resamples it to 16 kHz | Offer an opt-in `tts_sample_rate` to resample on the hub before sending | 27 % fewer bytes on the air; small, unless the link is slow |
| A long first sentence takes 0.3 to 0.5 s of phoonnx before any byte is sent | Streaming synthesis, sent as it is made, inside one BINARY message (FIRST chunk with a WAV header of unknown length, then MORE chunks). Needs a streaming send in hivemind-core/hivemind-bus-client and a streaming phoonnx call | First sound sooner by most of the first sentence's synthesis time; large, but spans three repos and the board's WAV header handling |
| The fork must be rebased for each upstream release | Get #74 and #75 merged upstream, then drop the fork's local version | One build less to maintain; small |

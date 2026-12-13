# Suggestions

| Problem | Proposed solution | Impact |
| --- | --- | --- |
| The board can play nothing until a whole 65000-byte Noise chunk has arrived: about 1.47 s of 22.05 kHz audio, so most sentences arrive whole first. A fresh TCP burst needs about 3 round trips for 65 KB (initial window of about 14 KB) | In hivemind-bus-client `NoiseTransport.send_message`, make the first chunk of a large BINARY message small, for example 4 to 8 KB. This needs no wire change: FIRST/MORE/LAST chunks may be any size up to the limit, and the board already plays from the FIRST chunk (`main/link.c`, marker 3) | First sound earlier by about 2 round trips for every uncached or prefetched sentence; medium. Needs an upstream hivemind-bus-client PR and a hub image |
| The hub sends phoonnx's 22.05 kHz WAV, and the board resamples it to 16 kHz | Offer an opt-in `tts_sample_rate` to resample on the hub before sending | 27 % fewer bytes on the air; small, unless the link is slow |
| A long first sentence takes 0.3 to 0.5 s of phoonnx before any byte is sent | Streaming synthesis, sent as it is made, inside one BINARY message (FIRST chunk with a WAV header of unknown length, then MORE chunks). Needs a streaming send in hivemind-core/hivemind-bus-client and a streaming phoonnx call | First sound sooner by most of the first sentence's synthesis time; large, but spans three repos and the board's WAV header handling |
| The fork must be rebased for each upstream release | Get #74 and #75 merged upstream, then drop the fork's local version | One build less to maintain; small |

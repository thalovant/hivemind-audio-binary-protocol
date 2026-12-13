# FAQ

## Why is there a Thalovant fork of the audio binary protocol?

To ship the TTS prefetch to Thalovant hubs before upstream releases it. The tag `2.2.3a2+thalovant.1` is upstream
2.2.3a2 plus one commit (`feat/tts-prefetch`); the wheel built from it is vendored by hivemind-runtime-image.

## Which clients get their replies synthesised ahead?

A connected client named in the reply's destination whose `allowed_types` include `speak:synth`
(`AudioBinaryProtocol._synth_clients`). A phone or web chat without `speak:synth` costs nothing.

## Can a prefetch and the client's own `speak:synth` both call the TTS server?

No, for the same voice and sentence: `_synth_shared` keys every synthesis by the TTS cache identity (voice and
sentence hash) and the second caller waits for the first. Only a failed or timed-out shared synthesis is redone.

## Which language does the prefetch use?

The one the client's `speak:synth` will get: the connection's session language (`client.sess`), or the language its
last `speak:synth` carried (`_synth_message_for`, `_remember_synth_lang`). The reply's own `lang` is not used,
because the TTS plugin reads the session (`TTS._get_ctxt`).

# Strip the wake word the recogniser wrote at the head of the words

**Off by default. Not run on a hub.** Everything here comes from the code and from offline tests with a stand-in STT.

## Why

A Thalovant Mini streams from 0.5 s before its trigger, so the wake word, or its tail, leads what the hub hears.
The recogniser writes it as it pleases: "Thalovant", "Televant", "vant", "Talavan", "movement". The Mini drops the
head from the words it asks about (`wake_strip` in `thalovant-esp32` `main/wake_strip.c`), but after the hub has
answered the words. Before this option the hub never stripped anything:

* `ASRHandler._transcribe_and_reply` sent the words as heard; `ASRHandler._transcribe_and_handle` injected them as heard.
* `EarlyTurns` (early skill) stripped only an exact word listed in `early_skill_wake_words` (`strip_wake_word`),
  and the production hub lists none. Its intent probe (`intent.service.intent.get`) saw "Thalovant, what time is it?".

Padatious, run offline on the date-time skill's `en-US` intents (the shipped 2.3.2a1 engine), gives the intent
`time.current` this confidence:

| Words | As heard | After the strip |
| --- | --- | --- |
| what time is it | 1.00 | 1.00 |
| Thalovant, what time is it? | 0.54 | 1.00 |
| Televant, what team is it? | none (best 0.09) | none (best 0.10) |
| movement, what time is it | 0.54 | 1.00 |
| vant what time is it | 0.68 | 1.00 |
| Talavan what time is it | 0.68 | 1.00 |

The padatious levels of ovos-core are 0.95 (high), 0.8 (medium) and 0.5 (low): a head word moves an exact match
from the high level to the low one. Which pipeline stage answers the probe on a hub was not run.

## What it does

With `strip_wake` on, `ASRHandler` drops a wake-word-like head from every transcription alternative
(`WakeStrip.apply_all`), before the answer is built, before `release_on_complete` judges it, before the early
skill starts on it and before a `handle_request` utterance is injected. The satellite then asks the same words the
early run was started with, so the run is adopted.

`strip_wake_head` is the firmware's rule: the first one to three words, joined, read as the word when they are
`thalovant`, a tail of it of 3 to 6 letters (`vant`, `lovant`; not `avant`, `vent`, `van`), within 3 edits of it
(2 for two or three words) when 7 to 12 letters long, or the stand-in model's `okay nabu`. It adds the one
mis-hearing seen on a hub that is far from the word (`movement`, 7 edits), as a first word only, and any words in
`strip_wake_words`. A question that has nothing after the word keeps its words ("Thalovant." stays; the Mini would
empty it).

## Caveats

* The hub does not know whether the turn started with the wake word. A turn started by a button or a follow-up that
  begins with `movement` or `vant` loses that word. Keep it off for satellites that send follow-ups without a wake word.
* A real sentence that begins with `movement` ("movement of the glacier ...") is stripped. Remove it from
  `OBSERVED_MISHEARINGS` if that matters more than the mis-hearing.
* A mis-hearing of the question words ("what team is it" for "what time is it") is not a wake-word problem; see
  `SUGGESTIONS.md`.

## Configuration

| Key | Environment | Default | Meaning |
| --- | --- | --- | --- |
| `strip_wake` | `HIVEMIND_AUDIO_STRIP_WAKE` | off | Switch on (`1`, `true`, `yes`, `on`). The config key wins over the environment. |
| `strip_wake_words` | `HIVEMIND_AUDIO_STRIP_WAKE_WORDS` | none | More single words to treat as the wake word, a list or a comma string. |

Code: `hivemind_audio_binary_protocol/wake_strip.py` (`strip_wake_head`, `WakeStrip`), `asr_handler.py`
(`ASRHandler.wake_strip`). Tests: `tests/test_wake_strip.py` (the firmware's host test, line for line, the six
transcripts, the handler with a stand-in STT). See also [Early skill](early_skill.md) and
`thalovant-esp32: docs/latency-levers.md`.

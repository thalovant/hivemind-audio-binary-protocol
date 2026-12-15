# FAQ

## Why is there a Thalovant fork of the audio binary protocol?

To ship the TTS prefetch and the latency fixes to Thalovant hubs before upstream releases them. This branch,
`2.2.3a2+thalovant.2`, is upstream 2.2.3a2 plus #74 (`feat/tts-prefetch`, three commits) and #75
(`perf/stt-off-transport-thread`). The wheel built from it is vendored by hivemind-runtime-image.

## Which clients get their replies synthesised ahead?

A connected client named in the reply's destination whose `allowed_types` include `speak:synth`
(`TTSHandler._synth_clients`). A phone or web chat without `speak:synth` costs nothing.

## Can a prefetch and the client's own `speak:synth` both call the TTS server?

No, for the same voice and sentence: `_synth_shared` keys every synthesis by the TTS cache identity (voice and
sentence hash), and the second caller waits for the first. A failed shared synthesis is redone. A request still
waiting after `tts_join_timeout` synthesises into a temporary file of its own (`_synth_private`), never into
the cache file the running synthesis is writing.

## Which language does the prefetch use?

The ones the client's `speak:synth` will get: the connection's session language (`client.sess`), or the two
languages its last `speak:synth` resolved to (`_synth_message_for`, `_remember_synth_lang`). One is the TTS
voice's (`TTS._get_ctxt`, from the session); the other is the dialog transformers' (`get_message_lang`, from
`data.lang`, else the session). The reply's own `data.lang` is not used.

## Can the board play a reply's sentences out of order?

Not from this plugin: `handle_speak_synth` gives each request a ticket on the agent bus thread, in arrival order,
and `_deliver_answer` sends an answer only after the client's earlier ones. A ready answer waits parked, without
holding a thread; an answer still owed `tts_join_timeout` after it was asked lets the next ones go. The board does not
read the WAV metadata (it is often compressed), so it relies on that order.

## Does a sentence being synthesised hold up the hub?

No. hivemind-ovos-agent-plugin calls bus handlers one at a time, on the thread that forwards every bus message to
the clients. The synthesis therefore runs on the answer pool, never on that thread. The binary STT (board
questions, `STT_AUDIO_TRANSCRIBE`) runs on the plugin's STT thread, never on the websocket IO loop that reads and
writes every connection.

## What does a board get when the hub's STT fails?

`recognizer_loop:transcribe.response` with `"transcriptions": []` and `"error": "stt_failed"`. Before
`thalovant.2`, the exception reached hivemind-core, which closed the connection with 1011, and the board
reconnected (about 2 s).

## Why are a reply's sentences synthesised one at a time?

phoonnx uses every core for one sentence. Two at once each took about twice as long, so the first sentence, the one
the user waits for, came later. In a local timing with a processor-sharing stub (sentences of 0.40/0.20/0.30 s), the
first sentence was sent at 758 ms with no limit and at 403 ms with one at a time. `SynthGate` runs the lowest order
(the earliest sentence asked or prefetched) first, and waits up to 0.2 s for an earlier sentence whose thread is
slower to arrive. `tts_synth_concurrency` raises the limit.

## What does `stt_incremental` change for a satellite?

Nothing on the wire. The hub starts the transcription of a question's audio when the stream has gone quiet, a
little before the upload's last chunk arrives, and answers with it if only quiet followed
(`IncrementalSTT.take`). If the person spoke again, the speculation failed or the stream was not followed, the whole
upload is transcribed as before. Off by default; see `docs/audio_flow.md`.

## Why can the answer text differ a little from the one-shot transcription?

The recogniser (Parakeet through onnx-asr) is sensitive to how much trailing quiet it is given: the same speech with
100 ms or 300 ms of quiet after it can come back with a different final full stop, `10` for `ten`, or one other
word. The speculation is decoded on audio that lacks the last chunks of quiet. Measurements are in
`MAINTENANCE_REPORT.md`.

## Does `stt_incremental` cost recogniser load?

Yes, a little. A speculation that is used replaces the one-shot request, so the extra requests are the speculations
that are thrown away (the person paused mid-sentence, or noise made the end not quiet). With the defaults, on made-up
speech in 15 languages: 1.13 requests per turn in a quiet room, 1.55 with babble at 10 dB, 1.86 with pink noise at
5 dB, 1.51 over all three, and about 1.3 times the audio seconds decoded. A trace-driven queue model (service time of
a request fitted on a laptop CPU, scaled to 0.4 s for a 3 s turn) shows the median answer after the close
improving by 75 to 160 ms at up to 30% utilisation, and a queue that grows without bound once the one-shot load alone
is above about 65% (1.5 times the requests). Guards: `stt_incremental_slow_ms` / `stt_incremental_cooldown_s` stop
speculating after a slow or failed one, `stt_incremental_max_pending` bounds the speculations in flight, and
`stt_incremental_wait_ms` stops waiting for one. `IncrementalSTT.stats` counts them.

## Which languages does `stt_incremental` follow?

The ones in `stt_incremental_langs`, by default `incremental.PROVEN_LANGS` (cs da de en fr sl uk): the languages whose
word error rate rose by at most one point, with 95% confidence, over 120 made-up turns each. es, it, nl, pl, pt and sv
are not proven yet (their intervals reach +1.0 to +2.3) and ru is +0.95 [0.0, +2.1]; `*` follows every language.

## Can the hub answer before the Mini has confirmed the question?

Only for intents an operator lists (`early_skill_allow`), and only with `early_skill` on. The hub probes the intent
with `intent.service.intent.get`, starts a listed read-only intent when the words exist, and holds every message it
produces until the Mini's own question arrives with the same words and context; then it sends them under the Mini's
request ids. A different question, or none within `early_skill_ttl_ms`, drops the answer. See
[docs/early_skill.md](docs/early_skill.md) (`EarlyTurns`).

## Why does a timer never start early?

It is not on the allow list, and nothing is allowed by default. A handler with a side effect (timers, alarms, home
control, lists, purchases, media) would run even if the Mini then discarded the words. The probe never runs a
handler, so an intent that is not listed waits for the Mini's question as before (`stats["not_allowed"]`).

## Why is the first question after a reconnect never early?

The early run copies the context (place, region, units, session) of the Mini's previous question. A connection that
has not asked yet has none, and a guess at the place could give another town's weather (`stats["no_context"]`).

## What does `release_on_complete` do, and is it safe to switch on?

It adds `"complete": true` or `false` to each `recognizer_loop:transcribe.response`, from `completeness.is_complete`
(the text ends with a sentence-final mark, has at least two words, does not end in an article, preposition,
conjunction, auxiliary, possessive, question word or number, and the language is one of the eleven measured, `release_langs`). A satellite built to read it
(a Thalovant Mini with `THALOVANT_RELEASE_ON_COMPLETE`) may then act on the words before its own quiet window is over;
others ignore the key. It saves time only when the hub's words come back sooner than that window, which they do with
`stt_incremental`. It is not proven on a hub or a board: the text rule fires on about four in ten pauses inside a
question (made-up speech, [docs/release.md](docs/release.md)), and a satellite that released early undoes it when the
person goes on. Keep it off until a canary has run.

## Why does `"complete": false` appear for a question that looks finished?

The reason is one of `no_terminal` (the recogniser did not end the text with `. ? !`), `trailing_function_word`,
`trailing_number`, `ellipsis`, `too_short`, `low_confidence`, `no_intent` or `unsupported_language`
(`Verdict.reason`). The rule errs towards false: a request that ends in a listed word is simply not released early.

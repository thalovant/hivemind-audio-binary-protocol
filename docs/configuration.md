# Configuration
<!-- agent-hint
covers: the binary_protocol block of server.json, its keys and defaults, the mycroft.conf fallback, transformers, TTS prefetch, incremental STT
source: hivemind_audio_binary_protocol/protocol.py, hivemind_audio_binary_protocol/transformers.py, hivemind_audio_binary_protocol/tts_handler.py, hivemind_audio_binary_protocol/asr_handler.py, hivemind_audio_binary_protocol/incremental.py
generated: no
verify: python3 docs/check_examples.py
see: audio_flow.md
-->

This page gives each configuration key of the plugin and says where a value comes from when you give none.

## Where the block is

hivemind-core reads `binary_protocol` from `~/.config/hivemind-core/server.json`. `module` names the plugin, and the
block with the same name holds the settings of the plugin:

```json
{
  "binary_protocol": {
    "module": "hivemind-audio-binary-protocol-plugin",
    "hivemind-audio-binary-protocol-plugin": {
      "stt": {
        "module": "ovos-stt-plugin-server",
        "ovos-stt-plugin-server": {"url": "<your STT server URL>"}
      },
      "tts": {
        "module": "ovos-tts-plugin-server",
        "ovos-tts-plugin-server": {"host": "<your TTS server URL>"}
      },
      "vad": {"module": "ovos-vad-plugin-silero"}
    }
  }
}
```

Each of `stt`, `tts` and `vad` is an OpenVoiceOS plugin block. It needs a `module` key. The settings of the plugin go
in a sub-block with the name of the plugin.

## Keys

| Key | Default | Effect |
| :--- | :--- | :--- |
| `stt` | none | The STT plugin and its settings. |
| `tts` | none | The TTS plugin and its settings. |
| `vad` | none | The VAD plugin and its settings. |
| `wake_word`, `wakeword` | `listener.wake_word` of `mycroft.conf` | The wake word of the microphone stream. `wakeword` wins when both are present. |
| `hotwords` | `hotwords` of `mycroft.conf` | The wake word definitions, one block for each name. |
| `audio_transformers` | `[]` | The names of the audio transformer plugins. |
| `utterance_transformers` | `[]` | The names of the utterance transformer plugins. |
| `metadata_transformers` | `[]` | The names of the metadata transformer plugins. |
| `dialog_transformers` | `[]` | The names of the dialog transformer plugins. |
| `tts_transformers` | `[]` | The names of the TTS transformer plugins. |
| `tts_prefetch` | `false` | Synthesizes a reply sentence before the client asks for its audio. |
| `stt_incremental` | `false` | Starts the transcription of a recording before its upload ends. See [Incremental STT](#incremental-stt). |
| `release_on_complete` | `false` | Adds `complete` to the answer of `STT_AUDIO_TRANSCRIBE`: `true` when the words read as a finished request, else `false`. See [Release on complete](release.md). |

All clients use the same wake word. The wake word must have an entry in `hotwords`. When it has none, the plugin raises
`ValueError` at startup.

## The mycroft.conf fallback

The fallback applies to the whole block. When the block is absent or empty, the plugin reads these values from
`mycroft.conf`:

| Plugin key | `mycroft.conf` key |
| :--- | :--- |
| `stt` | `stt` |
| `tts` | `tts` |
| `vad` | `listener.VAD` |
| `wake_word` | `listener.wake_word` |
| `hotwords` | `hotwords` |

In this case the plugin also takes the plugin names from each `*_transformers` section of `mycroft.conf`.
`tts_prefetch`, `stt_incremental` and `release_on_complete` stay `false`, unless `HIVEMIND_AUDIO_STT_INCREMENTAL`
turns the early transcription on. It stays off with audio transformers in either case.

A block with one key or more gets no such fallback for `stt`, `tts` and `vad`. When one of the three is absent, the
plugin does not start. `wake_word` and `hotwords` are different: the plugin reads each one from `mycroft.conf` when the
block does not have it.

## Transformers

A `*_transformers` key is a list of plugin names. The settings of each plugin come from the section with the same name
in `mycroft.conf`. An `order` list in that section sets the order of the chain and the plugins that run. Without it,
a lower priority number runs first.

An empty or absent list does not switch a chain off. The plugin then loads the plugins that the section of the same name
in `mycroft.conf` names. The default `mycroft.conf` of OpenVoiceOS names plugins in `utterance_transformers`.

Each chain applies to some requests only:

| Request | `audio_transformers` | `utterance_transformers` | `metadata_transformers` | `dialog_transformers` | `tts_transformers` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `RAW_AUDIO` | no | no | no | no | no |
| `STT_AUDIO_TRANSCRIBE` | yes | no | no | no | no |
| `STT_AUDIO_HANDLE` | yes | yes | yes | no | no |
| `recognizer_loop:b64_audio` | yes | yes | yes | no | no |
| `recognizer_loop:b64_transcribe` | yes | no | no | no | no |
| `speak:synth` | no | no | no | yes | yes |
| `speak:b64_audio`, `ovos.utterance.speak.b64` | no | no | no | no | yes |

An audio transformer that detects the language sets the STT language of a request that names none. A TTS transformer
works on a copy of the audio file, so the TTS cache does not change. The
[ovos-plugin-manager transformer page](https://github.com/OpenVoiceOS/ovos-plugin-manager/blob/dev/docs/transformers.md)
gives the plugin contract.

A transformer on the server applies to every client. Put an effect for one device on that satellite.

## TTS prefetch

A satellite asks for the audio of a reply with `speak:synth` after the reply text reaches it. With
`"tts_prefetch": true`, the plugin starts the synthesis when the agent sends `speak` or `ovos.utterance.speak`. The
later `speak:synth` then uses that synthesis.

The plugin prefetches a sentence only when all these conditions are true:

- A destination of the message is a connected client that may send `speak:synth`.
- No dialog transformer is loaded.
- The TTS cache is on (`enable_cache` in the TTS settings).

## Incremental STT

With `"stt_incremental": true`, the plugin starts the transcription of an `STT_AUDIO_TRANSCRIBE` or `STT_AUDIO_HANDLE`
recording when its audio goes quiet, before the upload ends. [Audio flow](audio_flow.md#incremental-stt) gives the
steps. When the block does not have the key, `HIVEMIND_AUDIO_STT_INCREMENTAL=1` in the environment also starts it.

It has these limits:

- It stays off when an audio transformer is loaded.
- It calls the STT plugin on two more threads, at the same time as the other STT requests. Use an STT plugin that
  permits this, for example one that sends the audio to a server.
- It adds STT requests. One upload can cause `stt_incremental_max_speculations` requests and one for the whole upload.

These keys go in the same block. The defaults are correct for a satellite that ends its upload after 300 ms of quiet.

| Incremental key | Default | Effect |
| :--- | :--- | :--- |
| `stt_incremental_langs` | `cs`, `da`, `de`, `en`, `fr`, `sl`, `uk` | The languages to follow, as a list or a comma-separated string. `fr` includes `fr-FR` and `fr-CA`. `*` follows all. Without the key, the plugin reads `HIVEMIND_AUDIO_STT_INCREMENTAL_LANGS`. |
| `stt_incremental_quiet_ms` | `140` | The quiet that starts an early transcription. |
| `stt_incremental_min_audio_ms` | `1000` | The audio that must arrive before the first early transcription. |
| `stt_incremental_max_tail_ms` | `500` | The longest quiet that can follow the audio of an early transcription that is used. |
| `stt_incremental_max_speculations` | `2` | The early transcriptions of one upload. |
| `stt_incremental_max_pending` | `4` | The early transcriptions of all clients that run or wait. |
| `stt_incremental_wait_ms` | `2500` | The longest time that the end of an upload waits for its early transcription. |
| `stt_incremental_slow_ms` | `1200` | An early transcription that takes longer starts the pause below. A failed one does too. |
| `stt_incremental_cooldown_s` | `30` | The pause, in seconds, in which no early transcription starts. |

---

[Home](index.md) · [Next →](audio_flow.md)

# START_VERSION_BLOCK
VERSION_MAJOR = 2
VERSION_MINOR = 2
VERSION_BUILD = 3
VERSION_ALPHA = 2
# END_VERSION_BLOCK


# Thalovant's build of this release: upstream 2.2.3a2 plus the TTS prefetch
# (JarbasHiveMind/hivemind-audio-binary-protocol#74, feat/tts-prefetch) and
# binary STT off the transport thread (#75, perf/stt-off-transport-thread), and two features that are OFF unless
# a hub turns them on: incremental STT (thalovant PR #1, upstream draft #76) and early skill (thalovant PR #2,
# upstream #77), and release_on_complete (a "complete" flag on the transcription answer, upstream #78, OFF by default).
VERSION_LOCAL = "thalovant.9"

__version__ = (
    f"{VERSION_MAJOR}.{VERSION_MINOR}.{VERSION_BUILD}"
    + (f"a{VERSION_ALPHA}" if VERSION_ALPHA else "")
    + (f"+{VERSION_LOCAL}" if VERSION_LOCAL else "")
)

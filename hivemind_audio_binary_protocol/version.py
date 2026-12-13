# START_VERSION_BLOCK
VERSION_MAJOR = 2
VERSION_MINOR = 2
VERSION_BUILD = 3
VERSION_ALPHA = 2
# END_VERSION_BLOCK


# Thalovant's build of this release: upstream 2.2.3a2 plus the TTS prefetch
# (JarbasHiveMind/hivemind-audio-binary-protocol#74, feat/tts-prefetch) and
# binary STT off the transport thread (#75, perf/stt-off-transport-thread).
VERSION_LOCAL = "thalovant.2"

__version__ = (
    f"{VERSION_MAJOR}.{VERSION_MINOR}.{VERSION_BUILD}"
    + (f"a{VERSION_ALPHA}" if VERSION_ALPHA else "")
    + (f"+{VERSION_LOCAL}" if VERSION_LOCAL else "")
)

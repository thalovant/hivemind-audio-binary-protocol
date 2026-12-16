"""``strip_wake``: a wake-word-like head the recogniser wrote is dropped from the words (off by default).

The firmware table is ``test/test_wake_strip.c`` of thalovant-esp32, line for line, so the hub and the Mini agree
on the words (the early run is adopted only when they do). Names in the sentences are made up.
"""
import pytest

from hivemind_audio_binary_protocol.asr_handler import ASRHandler
from hivemind_audio_binary_protocol.early import text_hash
from hivemind_audio_binary_protocol.wake_strip import (WakeStrip, edit_distance, fold_ascii, looks_like_wake_word,
                                                       strip_wake_head)
from tests.test_asr_handler import Host
from tests.test_stt_off_transport import PCM, bus_replies, make_client

#: What the firmware's host test asserts, as (heard, kept).
FIRMWARE_STRIPS = [
    ("Thalovant, what time is it?", "what time is it?"),
    ("thalovant what time is it", "what time is it"),
    ("Talavant, quelle heure est-il ?", "quelle heure est-il ?"),
    ("Talovan quelle heure est-il", "quelle heure est-il"),
    ("vant what time is it", "what time is it"),
    ("lovant, turn on the lights", "turn on the lights"),
    ("Thalo vant what's the weather", "what's the weather"),
    ("Ta lo vant allume la lumière", "allume la lumière"),
    ("Thélovant, quelle heure", "quelle heure"),
    ("Okay Nabu, what time is it?", "what time is it?"),
    ("OK nabu quelle heure", "quelle heure"),
    ("nabu what time is it", "what time is it"),
    ("Thalovant, Talent ist wichtig?", "Talent ist wichtig?"),
    ("Talovant tal vez mañana", "tal vez mañana"),
]
FIRMWARE_KEEPS = [
    "Okay, now what time is it", "Okay and then", "OK no", "What time is it", "Avant de partir, quelle heure",
    "Vent fort demain ?", "Talk to me", "The lights", "Elephants are big", "",
    "Talent ist wichtiger als Glück?", "Tal der Könige, wie weit ist das?", "Tal vez llueva mañana?",
    "Talento y trabajo, qué dice el refrán?", "Talvez chova amanhã?", "Talento não basta, né?",
    "Tal van mensen komen morgen", "Talentti vai työ?", "Talep var mı?", "Талант важнее?",
]
#: The turns the hub was heard to get wrong, with the words a question needs.
HEARD = [
    ("what time is it", "what time is it"),
    ("Thalovant, what time is it?", "what time is it?"),
    ("Televant, what team is it?", "what team is it?"),
    ("movement, what time is it", "what time is it"),
    ("vant what time is it", "what time is it"),
    ("Talavan what time is it", "what time is it"),
]


@pytest.mark.parametrize("heard,kept", FIRMWARE_STRIPS)
def test_strips_what_the_firmware_strips(heard, kept):
    assert strip_wake_head(heard) == kept


@pytest.mark.parametrize("heard", FIRMWARE_KEEPS)
def test_keeps_what_the_firmware_keeps(heard):
    assert strip_wake_head(heard) == heard


@pytest.mark.parametrize("heard,kept", HEARD)
def test_the_transcripts_seen_on_a_hub(heard, kept):
    assert strip_wake_head(heard) == kept


def test_stripped_words_hash_like_the_question_the_mini_asks():
    assert text_hash(strip_wake_head("Televant, what time is it?")) == text_hash("what time is it")


@pytest.mark.parametrize("heard", ["Thalovant.", "Thalovant", "movement?", "vant, ", "Thalo vant!", "Okay Nabu"])
def test_a_question_with_nothing_after_the_word_keeps_its_words(heard):
    assert strip_wake_head(heard) == heard


def test_only_the_first_words_are_looked_at():
    assert strip_wake_head("what time is it, Thalovant?") == "what time is it, Thalovant?"
    assert strip_wake_head("tell me about the movement of ice") == "tell me about the movement of ice"
    assert strip_wake_head("Thalovant, Thalovant, what time is it") == "Thalovant, what time is it"


def test_movement_is_only_dropped_as_the_first_word_alone():
    assert strip_wake_head("movement, what time is it") == "what time is it"
    assert strip_wake_head("the movement, what time is it") == "the movement, what time is it"
    assert not looks_like_wake_word("movementwhat", 2)


def test_extra_words_come_from_the_operator():
    assert strip_wake_head("Talavera what time is it") == "Talavera what time is it"
    assert strip_wake_head("Talavera what time is it", ("talavera",)) == "what time is it"


def test_not_a_string_is_left_alone():
    assert strip_wake_head(None) is None  # type: ignore[arg-type]
    assert strip_wake_head("   ") == "   "


def test_the_helpers_match_the_firmware_numbers():
    assert edit_distance("televant", "thalovant") == 3 and edit_distance("movement", "thalovant") == 7
    assert edit_distance("a" * 24, "b") == 99
    assert fold_ascii("Thélovant œuvre") == "Thelovant oeuvre"


def test_off_by_default_and_on_by_flag_or_config(monkeypatch):
    monkeypatch.delenv("HIVEMIND_AUDIO_STRIP_WAKE", raising=False)
    monkeypatch.delenv("HIVEMIND_AUDIO_STRIP_WAKE_WORDS", raising=False)
    assert not WakeStrip.from_config({}).enabled
    assert WakeStrip.from_config({}).apply("Thalovant, what time is it") == "Thalovant, what time is it"
    assert WakeStrip.from_config({"strip_wake": True}).enabled
    monkeypatch.setenv("HIVEMIND_AUDIO_STRIP_WAKE", "1")
    assert WakeStrip.from_config(None).enabled
    assert not WakeStrip.from_config({"strip_wake": "off"}).enabled  # the plugin's config wins over the environment
    monkeypatch.setenv("HIVEMIND_AUDIO_STRIP_WAKE_WORDS", "Talavéra, , other")
    assert WakeStrip.from_config({}).extra == ("talavera", "other")
    assert WakeStrip.from_config({"strip_wake_words": ["Zoé Bérubé"]}).extra == ("zoeberube",)


def test_apply_all_strips_every_alternative_and_keeps_confidences():
    on = WakeStrip(enabled=True)
    assert on.apply_all([("Televant, what time is it", 0.9), ("movement, what time is it", 0.4)]) == [
        ("what time is it", 0.9), ("what time is it", 0.4)]
    alts = [("Televant, what time is it", 0.9)]
    assert WakeStrip().apply_all(alts) is alts


class SayingSTT:
    """A stand-in STT that hears the words it is given."""

    def __init__(self, words: str) -> None:
        self.words = words

    def transcribe(self, audio, lang=None):
        return [(self.words, 1.0)]


class FlaggedHost(Host):
    def __init__(self, words: str, config: dict) -> None:
        super().__init__(SayingSTT(words))
        self.config = config


def test_handler_with_the_flag_off_sends_the_words_as_heard(monkeypatch):
    monkeypatch.delenv("HIVEMIND_AUDIO_STRIP_WAKE", raising=False)
    handler = ASRHandler(FlaggedHost("Televant, what team is it?", {}))
    client = make_client()
    handler.handle_transcribe_request(PCM, 16000, 2, "en-us", client)
    handler.worker.join()
    reply, = bus_replies(client, "recognizer_loop:transcribe.response")
    assert reply.data["transcriptions"] == [("Televant, what team is it?", 1.0)]


@pytest.mark.parametrize("heard,kept", HEARD)
def test_handler_with_the_flag_on_answers_and_hands_over_the_stripped_words(heard, kept):
    handler = ASRHandler(FlaggedHost(heard, {"strip_wake": True}))
    seen = []
    handler.on_transcribed = lambda client, tx: seen.append(tx)
    client = make_client()
    handler.handle_transcribe_request(PCM, 16000, 2, "en-us", client)
    handler.worker.join()
    reply, = bus_replies(client, "recognizer_loop:transcribe.response")
    assert reply.data["transcriptions"] == [(kept, 1.0)]
    assert seen == [[(kept, 1.0)]]  # the early skill starts on the same words the satellite will ask


def test_handler_with_the_flag_on_injects_the_stripped_utterance():
    host = FlaggedHost("Talavan what time is it", {"strip_wake": True})
    handler = ASRHandler(host)
    client = make_client()
    handler.handle_handle_request(PCM, 16000, 2, "en-us", client)
    handler.worker.join()
    (msg, sent_to), _ = host.hm_protocol.handle_inject_agent_msg.call_args
    assert msg.data["utterances"] == ["what time is it"] and sent_to is client

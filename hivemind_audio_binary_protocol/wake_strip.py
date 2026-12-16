"""Drop a wake word the recogniser wrote, wrongly, at the head of the words (``strip_wake``, off by default).

A Thalovant Mini streams from half a second before its trigger, so the word, or its tail, leads what the hub hears,
and the recogniser writes it as it pleases: "Thalovant", "Televant", "vant", "Talavan", "movement". Its firmware
drops that head from the words it asks about (``main/wake_strip.c`` in thalovant-esp32), but only after the hub
answered the words, and only for the spellings its rules know. The hub's early-skill probe and a satellite that
sends no question of its own (``handle_request``) see the raw words, and a padatious intent that matches
"what time is it" at 1.0 matches "Thalovant, what time is it?" at 0.54 (measured, docs/wake_strip.md).

``strip_wake_head`` is the firmware's rule ported line for line (so the hub and the Mini agree on the words, which
the early run's adoption needs), plus a short list of mis-hearings that are far from the word by edit distance
(``movement``) and an operator's own extras. It only looks at the first one to three words. A question that has
nothing after such a word keeps its words.

Nothing here logs or stores the person's words.
"""
import os
import re
import unicodedata
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

#: The wake word, folded to ASCII lower case.
WAKE_WORD = "thalovant"
#: Mis-hearings seen on a real hub that are too far from the word for the edit distance rule. Only as the first word.
OBSERVED_MISHEARINGS = ("movement",)
#: The stand-in model's word until Thalovant's own is on the Mini (``stand_in`` in the firmware).
STAND_IN_WORD = "okaynabu"
#: Most words looked at, as the firmware.
MAX_HEAD_WORDS = 3
#: Words that end like the wake word but are common words (``tail_of_word``).
_NOT_A_TAIL = ("avant", "vent", "van")
_TRUTHY = ("1", "true", "yes", "on")
_ENV_FLAG = "HIVEMIND_AUDIO_STRIP_WAKE"
_ENV_EXTRA = "HIVEMIND_AUDIO_STRIP_WAKE_WORDS"
_FOLDS = {"œ": "oe", "æ": "ae", "ß": "ss", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "ı": "i"}
_WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", re.UNICODE)


def fold_ascii(text: str) -> str:
    """The words down to plain ASCII letters (``é`` to ``e``, ``œ`` to ``oe``), as ``text_fold_ascii`` does on the Mini.

    Args:
        text: Any text.

    Returns:
        ``text`` with accents dropped; letters with no ASCII form (Cyrillic, CJK) are kept as they are.
    """
    text = "".join(_FOLDS.get(c.lower(), c) for c in text)
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def edit_distance(a: str, b: str) -> int:
    """Levenshtein distance (the firmware's ``distance``; it answers 99 when either word is 24 letters or more).

    Args:
        a: One word.
        b: Another.

    Returns:
        The number of single-letter edits between them.
    """
    if len(a) >= 24 or len(b) >= 24:
        return 99
    row = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        diag, row[0] = row[0], i
        for j in range(1, len(b) + 1):
            up = row[j]
            row[j] = min(diag + (a[i - 1] != b[j - 1]), up + 1, row[j - 1] + 1)
            diag = up
    return row[len(b)]


def _is_tail(word: str) -> bool:
    """A 3 to 6 letter tail of the wake word the pre-roll may leave ("vant", "lovant"); not "avant", "vent", "van"."""
    return 3 <= len(word) <= 6 and word not in _NOT_A_TAIL and WAKE_WORD.endswith(word)


def _is_stand_in(letters: str, words: int) -> bool:
    """The stand-in model's word: "okay nabu", "ok nabu", "nabu"."""
    if words == 1:
        return letters == "nabu"
    if words > 3:
        return False
    return edit_distance(letters, STAND_IN_WORD) <= 2 or edit_distance(letters, "oknabu") <= 1


def looks_like_wake_word(letters: str, words: int, extra: Sequence[str] = ()) -> bool:
    """Whether the first ``words`` words, joined as lower case letters, read as the wake word.

    Args:
        letters: The words' letters, folded to ASCII, joined with nothing between.
        words: How many words they were (1 to 3).
        extra: More single words to accept as the first word (already folded, lower case).

    Returns:
        True for the word, a tail of it, a word within 3 letters of it (2 for two or three words), the stand-in
        model's word, or a listed mis-hearing.
    """
    if _is_stand_in(letters, words):
        return True
    if words == 1 and (letters in OBSERVED_MISHEARINGS or letters in extra):
        return True
    n = len(letters)
    if n < 3:
        return False
    if words == 1 and _is_tail(letters):
        return True
    if n < 7 or n > 12:
        return False
    return edit_distance(letters, WAKE_WORD) <= (3 if words == 1 else 2)


def _head_words(text: str) -> List[Tuple[int, str]]:
    """The first ``MAX_HEAD_WORDS`` words of ``text`` as (end offset, folded lower case letters)."""
    found: List[Tuple[int, str]] = []
    for m in _WORD.finditer(text):
        found.append((m.end(), re.sub(r"[^a-z]", "", fold_ascii(m.group()).lower())))
        if len(found) == MAX_HEAD_WORDS:
            break
    return found


def strip_wake_head(text: str, extra: Sequence[str] = ()) -> str:
    """Drop a leading wake-word-like head, and the punctuation and spaces after it.

    Args:
        text: The transcription.
        extra: More single words an operator knows the recogniser writes for the wake word.

    Returns:
        ``text`` without its head, or ``text`` unchanged when nothing looks like the word or when nothing
        would be left (a question made of that one word keeps its words).
    """
    if not isinstance(text, str) or not text.strip():
        return text
    head = _head_words(text)
    joined = ""
    take = 0
    for count, (_, letters) in enumerate(head, start=1):
        joined += letters
        if looks_like_wake_word(joined, count, extra):
            take = count
            break
    if not take:
        return text
    rest = text[head[take - 1][0]:].lstrip(" \t\r\n,.;:!? ")
    return rest if rest else text


@dataclass(frozen=True)
class WakeStrip:
    """The ``strip_wake`` settings: off unless asked for.

    Attributes:
        enabled: Whether the head is stripped at all.
        extra: Extra single words to treat as the wake word, folded lower case.
    """
    enabled: bool = False
    extra: Tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_config(cls, config: Optional[dict]) -> "WakeStrip":
        """Read ``strip_wake`` and ``strip_wake_words`` from the plugin's config block, or the environment.

        Args:
            config: The plugin's config block (may be empty).

        Returns:
            The settings; ``HIVEMIND_AUDIO_STRIP_WAKE=1`` or ``strip_wake: true`` switches it on,
            ``HIVEMIND_AUDIO_STRIP_WAKE_WORDS`` or ``strip_wake_words`` (list or comma string) adds words.
        """
        config = config or {}
        flag = config.get("strip_wake", os.environ.get(_ENV_FLAG, ""))
        enabled = flag is True or str(flag).lower() in _TRUTHY
        raw = config.get("strip_wake_words") or os.environ.get(_ENV_EXTRA, "")
        words = raw.split(",") if isinstance(raw, str) else list(raw)
        extra = tuple(w for w in (re.sub(r"[^a-z]", "", fold_ascii(str(x)).lower()) for x in words) if w)
        return cls(enabled=enabled, extra=extra)

    def apply(self, text: str) -> str:
        """``strip_wake_head`` when enabled, else ``text`` as it is."""
        return strip_wake_head(text, self.extra) if self.enabled else text

    def apply_all(self, transcriptions: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
        """Each alternative of a transcription answer, stripped when enabled (the same list when it is not)."""
        if not self.enabled:
            return transcriptions
        return [(self.apply(t), c) if isinstance(t, str) else (t, c) for t, c in transcriptions]

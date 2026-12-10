"""Preferring authentic hadiths, by the grade their publisher gave.

A group is only a key for ordering. It is never shown or stored, and no text is changed: a grade
is reported exactly as published.
"""

import re
from enum import IntEnum

from sanad_agentic_rag.models import HadithResult
from sanad_agentic_rag.normalize import matching_copy

_QUOTED = re.compile('«([^»]*)»|"([^"]*)"|“([^”]*)”')
_WEAK_WORDS = {"ضعيف", "ضعيفة", "موضوع", "منكر"}
_WEAK_PHRASES = (" غير صحيح ", " ليس بصحيح ", " لا يصح ")
SAME_MATN = 0.9
"""How alike, by word triples, two quoted texts must be to count as one narration."""


class GradeGroup(IntEnum):
    """Lower comes first."""

    SAHIH = 1
    HASAN = 2
    OTHER = 3
    WEAK = 4


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", matching_copy(text))


def grade_group(grade: str | None) -> GradeGroup:
    """A grade that names more than one level counts as the lowest it names."""
    words = _words(grade or "")
    phrase = f" {' '.join(words)} "
    if _WEAK_WORDS.intersection(words) or any(p in phrase for p in _WEAK_PHRASES):
        return GradeGroup.WEAK
    # A judgement of the narrators, not of the hadith.
    if "رجاله" in words:
        return GradeGroup.OTHER
    # "حسن صحيح" is one term, not a mix of two levels.
    if "حسن" in phrase.replace(" حسن صحيح ", " صحيح ").split():
        return GradeGroup.HASAN
    if any(word.startswith(("صحيح", "صحح", "تصحيح")) for word in words):
        return GradeGroup.SAHIH
    return GradeGroup.OTHER


def _triples(text: str) -> set[tuple[str, ...]]:
    """Of the quoted parts only, so that different narrators do not hide the same wording."""
    words = _words(" ".join("".join(parts) for parts in _QUOTED.findall(text)))
    # Too few words to tell two narrations apart.
    return {tuple(words[i : i + 3]) for i in range(len(words) - 2)} if len(words) >= 5 else set()


def same_matn(one: HadithResult, other: HadithResult) -> bool:
    a, b = _triples(one.text), _triples(other.text)
    if a and b:
        return len(a & b) / len(a | b) >= SAME_MATN
    return _words(one.text) == _words(other.text)


def prefer_authentic(
    selected: list[HadithResult], candidates: list[HadithResult]
) -> list[HadithResult]:
    """The selection with one record per narration, the better graded groups first.

    Of the records with the same matn among `candidates`, the best graded stands for them all; on
    equal grades, the one selected first. Records are never merged. Within a group the order of
    `selected`, most relevant first, is kept.
    """
    kept: list[HadithResult] = []
    for record in selected:
        if any(same_matn(record, other) for other in kept):
            continue
        twins = [record, *(c for c in candidates if c.id != record.id and same_matn(record, c))]
        kept.append(min(twins, key=lambda r: grade_group(r.grade)))
    return sorted(kept, key=lambda r: grade_group(r.grade))

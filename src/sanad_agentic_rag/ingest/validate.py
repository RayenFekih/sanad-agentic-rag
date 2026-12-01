"""Checks across a whole dataset.

Each function raises ValidationFailed for problems that must stop an ingest, and returns
warnings for gaps that are only reported.
"""

from collections import Counter
from collections.abc import Iterable, Sequence

from sanad_agentic_rag.models import AyahRecord, HadithData

EXPECTED_SURAS = 114
EXPECTED_AYAT = 6236


class ValidationFailed(ValueError):
    pass


def _sample(values: Iterable[object], limit: int = 5) -> str:
    items = sorted(values)
    more = f" and {len(items) - limit} more" if len(items) > limit else ""
    return ", ".join(str(v) for v in items[:limit]) + more


def _duplicates(values: Iterable[object]) -> list:
    return [value for value, count in Counter(values).items() if count > 1]


def validate_quran(
    records: Sequence[AyahRecord], other_keys: dict[str, set[tuple[int, int]]]
) -> list[str]:
    """Check one Quran dataset, also against the Quran datasets already stored."""
    errors = []
    keys = [(r.sura, r.aya) for r in records]
    if duplicated := _duplicates(keys):
        errors.append(f"duplicate sura:aya keys: {_sample(duplicated)}")
    if len(records) != EXPECTED_AYAT:
        errors.append(f"expected {EXPECTED_AYAT} ayat, found {len(records)}")
    suras = {sura for sura, _ in keys}
    if len(suras) != EXPECTED_SURAS:
        errors.append(f"expected {EXPECTED_SURAS} suras, found {len(suras)}")
    for name, existing in other_keys.items():
        if difference := set(keys) ^ existing:
            errors.append(f"keys differ from stored {name}: {_sample(difference)}")
    if errors:
        raise ValidationFailed("; ".join(errors))
    return []


def validate_hadith(data: HadithData) -> list[str]:
    errors = []
    ids = [h.id for h in data.hadiths]
    category_ids = [c.id for c in data.categories]
    if not ids:
        errors.append("no hadith found")
    if duplicated := _duplicates(ids):
        errors.append(f"duplicate hadith ids: {_sample(duplicated)}")
    if duplicated := _duplicates(category_ids):
        errors.append(f"duplicate category ids: {_sample(duplicated)}")
    if errors:
        raise ValidationFailed("; ".join(errors))

    warnings = []
    for field in ("grade", "attribution", "explanation", "reference"):
        if missing := [h.id for h in data.hadiths if not getattr(h, field)]:
            warnings.append(f"{len(missing)} hadith without {field}: {_sample(missing)}")
    if missing := [h.id for h in data.hadiths if not h.category_ids]:
        warnings.append(f"{len(missing)} hadith without category: {_sample(missing)}")
    if blank := [h.id for h in data.hadiths if any(not w.meaning for w in h.words_meanings or [])]:
        warnings.append(f"{len(blank)} hadith with a blank word meaning: {_sample(blank, 10)}")
    known = set(category_ids)
    if unknown := {c for h in data.hadiths for c in h.category_ids} - known:
        warnings.append(f"links to unknown categories: {_sample(unknown)}")
    return warnings

"""What an answer or a search looks like to a caller: plain data, ready to send as JSON.

Source text, grades and attributions are passed through exactly as stored, and a missing value
stays null. Nothing a model wrote is here: planner queries and reviewer reasons are not evidence.
"""

from sanad_agentic_rag.models import Answer, HadithResult, QuranResult, SearchResults

MAX_QUESTION = 2000
"""Characters. A longer question is refused before anything is called."""


def _quran(result: QuranResult) -> dict:
    return result.model_dump(mode="json", exclude={"score", "matched"})


def _hadith(result: HadithResult) -> dict:
    return result.model_dump(mode="json", exclude={"score", "category_ids"})


def _records(ayat: list[QuranResult], hadith: list[HadithResult]) -> dict:
    used = [source for result in ayat for source in result.sources]
    used += [result.source for result in hadith]
    return {
        "ayat": [_quran(result) for result in ayat],
        "hadith": [_hadith(result) for result in hadith],
        # The publishers ask to be named wherever their text is shown.
        "attributions": list(dict.fromkeys(f"{s.attribution} (version {s.version})" for s in used)),
    }


def hadith_view(result: HadithResult) -> dict:
    return _records([], [result])


def answer_view(answer: Answer) -> dict:
    return {
        "status": answer.status.value,
        "message": answer.message,
        "effort": answer.effort.value if answer.effort else None,
        "exact_match": answer.exact_match,
        **_records(answer.ayat, answer.hadith),
    }


def search_view(found: SearchResults) -> dict:
    return {
        "mode": found.mode.value,
        "exact_match": found.exact_match,
        **_records(found.ayat, found.hadith),
    }

"""What an answer or a search looks like to a caller: plain data, ready to send as JSON.

Source text, grades and attributions are passed through exactly as stored, and a missing value
stays null. What a model wrote, the planner's queries and the reviewer's reasons, is not evidence:
it is left out unless asked for, and then sits apart under `trace`.
"""

import logging

import httpx
from openai import OpenAIError
from opensearchpy import OpenSearchException

from sanad_agentic_rag.models import (
    Answer,
    HadithResult,
    QuranResult,
    SearchResults,
    UpstreamError,
)

log = logging.getLogger(__name__)

MAX_QUESTION = 2000
"""Characters. A longer question is refused before anything is called."""

FAILURES = (OpenSearchException, OpenAIError, httpx.HTTPError, ValueError)
"""The errors of a library call that `explain` can put into words."""


def explain(error: Exception) -> tuple[int, str]:
    """An HTTP status and a message that is safe to send back: no traceback, address or key."""
    if isinstance(error, UpstreamError):
        # What the provider said can hold addresses and account details: it goes to the log only.
        log.warning("a model API failed: %s", error)
        return 502, error.public
    if isinstance(error, OpenSearchException):
        return 503, "the search index did not answer; is OpenSearch running?"
    if isinstance(error, OpenAIError | httpx.HTTPError):
        return 502, f"a model API call failed ({type(error).__name__})"
    message = str(error)[:200]
    return 404 if message.startswith("no such ") else 400, message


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


def _trace(answer: Answer) -> dict:
    """How the answer was found. Queries and reasons here were written by a model."""
    given = answer.model_dump(
        mode="json",
        include={
            "route",
            "route_confidence",
            "model",
            "plan",
            "tool_calls",
            "review",
            "turns",
            "prompt_tokens",
            "completion_tokens",
            "router_tokens",
        },
    )
    return given


def answer_view(answer: Answer, *, trace: bool = False) -> dict:
    view = {
        "status": answer.status.value,
        "message": answer.message,
        "effort": answer.effort.value if answer.effort else None,
        "exact_match": answer.exact_match,
        **_records(answer.ayat, answer.hadith),
    }
    if trace:
        view["trace"] = _trace(answer)
    return view


def search_view(found: SearchResults) -> dict:
    return {
        "mode": found.mode.value,
        "exact_match": found.exact_match,
        **_records(found.ayat, found.hadith),
    }

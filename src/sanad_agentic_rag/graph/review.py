"""The reviewer: reads what both researchers selected and may ask for more searching.

It judges coverage and nothing else. It never selects, edits or adds a record; a follow-up it asks
for is run by the researcher of that source, which selects as before. Code checks every follow-up,
and a reviewer that fails leaves the first round's results as they are.
"""

import httpx
from openai import OpenAIError

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.model import Chat, review_format
from sanad_agentic_rag.graph.research import ATTEMPTS, Findings
from sanad_agentic_rag.graph.tools import Result, entry
from sanad_agentic_rag.graph.validate import check_review
from sanad_agentic_rag.models import AnswerStatus, FollowUp, Record, SourceType
from sanad_agentic_rag.search.query import Searcher

GLANCE = 60
"""Characters of a record that was not selected, enough to tell what it is about."""


class Reviewed(Record):
    """What one review came to."""

    followups: list[FollowUp] = []
    failed: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0


def worth_reviewing(findings: list[Findings]) -> bool:
    """Whether more searching could help: not after a ruling, nor if nothing was reviewed."""
    statuses = {f.status for f in findings}
    return (
        bool(findings) and AnswerStatus.RULING not in statuses and statuses != {AnswerStatus.FAILED}
    )


def _label(source: SourceType, findings: Findings, result: Result) -> str:
    """The researcher's own label: its order of discovery, behind A or H."""
    return f"{'A' if source is SourceType.QURAN else 'H'}{findings.retrieved.index(result) + 1}"


def _section(searcher: Searcher, found: Findings) -> str:
    chosen = [_label(found.source, found, r) for r in found.selected]
    selected = "\n\n".join(
        entry(searcher, label, result) for label, result in zip(chosen, found.selected, strict=True)
    )
    rest = [
        f"[{label}] {searcher.model_text(result)[:GLANCE]}"
        for result in found.retrieved
        if (label := _label(found.source, found, result)) not in chosen
    ]
    return prompts.REVIEW_SECTION.format(
        source=prompts.REVIEW_SOURCES[found.source.value],
        status=found.status.value,
        selected=selected or prompts.NOTHING_SELECTED,
        rest="\n".join(rest) or prompts.NOTHING_ELSE,
    )


def review(
    chat: Chat,
    searcher: Searcher,
    settings: Settings,
    query: str,
    findings: list[Findings],
    tried: dict[SourceType, list[str]],
    allowed: list[SourceType],
) -> Reviewed | None:
    """The follow-ups the reviewer wants, or None when there was nothing to review.

    `findings` holds one entry per source. `tried` are the queries already searched, which a
    follow-up may not repeat. A reply that is not a review is asked for once more, then given up.
    """
    if not worth_reviewing(findings):
        return None
    sections = "\n\n".join(_section(searcher, found) for found in findings)
    searched = "\n".join(
        f"{source.value}: {' | '.join(queries)}" for source, queries in tried.items() if queries
    )
    messages = [
        {
            "role": "system",
            "content": prompts.REVIEW_SYSTEM.format(limit=settings.review_max_followups),
        },
        {
            "role": "user",
            "content": prompts.REVIEW_USER.format(
                question=query.strip(), sections=sections, tried=searched
            ),
        },
    ]
    model = settings.review_model or settings.chat_model
    prompt_tokens = completion_tokens = 0
    for _ in range(ATTEMPTS):
        try:
            reply = chat(model, messages, review_format())
        except (OpenAIError, httpx.HTTPError):
            break
        prompt_tokens += reply.prompt_tokens
        completion_tokens += reply.completion_tokens
        try:
            followups = check_review(reply.content, allowed, tried, settings.review_max_followups)
        except ValueError:
            continue
        return Reviewed(
            followups=followups, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens
        )
    return Reviewed(failed=True, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)

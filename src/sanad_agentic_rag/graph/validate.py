"""Code checks on what the model returned. They do not judge whether the choice is a good one."""

from sanad_agentic_rag.graph.model import Plan, ReviewReply, Selection
from sanad_agentic_rag.models import AnswerStatus, FollowUp, Route, SourceType
from sanad_agentic_rag.normalize import matching_copy


def check_route(choice: str) -> Route:
    """Raises `ValueError` if the router named a route that does not exist."""
    try:
        return Route(choice)
    except ValueError:
        raise ValueError(f"the router chose {choice!r}, which is not a route") from None


def check_plan(
    content: str, query: str, sources: list[SourceType], limit: int
) -> dict[SourceType, list[str]]:
    """The queries to search for each of `sources`, and no other source.

    The question as asked always comes first. The planner's queries follow, without empty or
    repeated ones, up to `limit` in all. A reply that is not a plan adds nothing.
    """
    try:
        plan = Plan.model_validate_json(content)
    except ValueError:
        plan = Plan()
    checked = {}
    for source in sources:
        queries: dict[str, str] = {}
        for text in (query, *getattr(plan, source.value)):
            key = " ".join(matching_copy(text).split())
            if key:
                queries.setdefault(key, text.strip())
        checked[source] = list(queries.values())[:limit] or [query]
    return checked


def check_review(
    content: str,
    allowed: list[SourceType],
    tried: dict[SourceType, list[str]],
    limit: int,
) -> list[FollowUp]:
    """The follow-ups to run, which may be none. Raises `ValueError` if the reply is not a review.

    A follow-up is kept only for an allowed source, with a query and a reason, and only if that
    source has not searched it already. The first `limit` are kept. `enough` means none.
    """
    review = ReviewReply.model_validate_json(content)
    if review.enough:
        return []
    seen = {
        source: {" ".join(matching_copy(q).split()) for q in queries}
        for source, queries in tried.items()
    }
    kept = []
    for followup in review.followups:
        key = " ".join(matching_copy(followup.query).split())
        searched = seen.setdefault(followup.source, set())
        if followup.source not in allowed or not key or not followup.reason.strip():
            continue
        if key in searched:
            continue
        searched.add(key)
        kept.append(
            FollowUp(
                source=followup.source, query=followup.query.strip(), reason=followup.reason.strip()
            )
        )
    return kept[:limit]


def check_selection(content: str, labels: list[str]) -> Selection:
    """Raises `ValueError` with a reason that can be shown to the model."""
    selection = Selection.model_validate_json(content)
    status = AnswerStatus(selection.status)
    if status is AnswerStatus.FAILED:
        raise ValueError("status is not one of the allowed values")
    unknown = [label for label in selection.selected if label not in labels]
    if unknown:
        raise ValueError(f"unknown labels: {', '.join(unknown)}")
    if len(set(selection.selected)) != len(selection.selected):
        raise ValueError("a label is repeated")
    if status is AnswerStatus.ANSWERED and not selection.selected:
        raise ValueError("answered needs at least one label")
    if status is AnswerStatus.INSUFFICIENT and selection.selected:
        raise ValueError("insufficient_evidence takes no labels")
    return selection

"""Code checks on what the model returned. They do not judge whether the choice is a good one."""

from sanad_agentic_rag.graph.model import Selection
from sanad_agentic_rag.models import AnswerStatus, Route


def check_route(choice: str) -> Route:
    """Raises `ValueError` if the router named a route that does not exist."""
    try:
        return Route(choice)
    except ValueError:
        raise ValueError(f"the router chose {choice!r}, which is not a route") from None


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

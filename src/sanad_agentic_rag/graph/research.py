"""Research: planning what to search in each source.

The plan holds search queries only. They are never shown, and no answer is written.
"""

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.model import Chat, Reply, plan_format
from sanad_agentic_rag.graph.validate import check_plan
from sanad_agentic_rag.models import SourceType
from sanad_agentic_rag.search.query import is_quoted


def make_plan(
    chat: Chat, settings: Settings, query: str, sources: list[SourceType]
) -> tuple[dict[SourceType, list[str]], Reply | None]:
    """The queries for each of `sources`, and the model's reply, None if it was not called.

    A quoted phrase is searched as typed, so there is nothing to plan.
    """
    query = query.strip()
    if is_quoted(query):
        return {source: [query] for source in sources}, None
    limit = settings.plan_max_queries
    messages = [
        {"role": "system", "content": prompts.PLAN_SYSTEM.format(limit=limit)},
        {"role": "user", "content": query},
    ]
    reply = chat(settings.chat_model, messages, plan_format())
    return check_plan(reply.content, query, sources, limit), reply

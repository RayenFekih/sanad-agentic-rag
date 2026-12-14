"""The entry point: run one question through the graph."""

from collections.abc import Sequence

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph.build import graph
from sanad_agentic_rag.graph.model import (
    Chat,
    Router,
    ToolChat,
    settings_chat,
    settings_router,
    settings_tool_chat,
)
from sanad_agentic_rag.graph.nodes import Context, State
from sanad_agentic_rag.models import Answer, Effort, SourceType
from sanad_agentic_rag.search.query import Searcher


class Answerer:
    """Holds what is reused between questions. Close it, or use it in a `with` block."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        searcher: Searcher | None = None,
        router: Router | None = None,
        chat: Chat | None = None,
        agent: ToolChat | None = None,
    ) -> None:
        settings = settings or Settings()
        self._settings = settings
        self._searcher = searcher or Searcher(settings)
        self._context = Context(
            settings,
            self._searcher,
            router or settings_router(settings),
            chat or settings_chat(settings),
            agent or settings_tool_chat(settings),
        )

    def __enter__(self) -> "Answerer":
        return self

    def __exit__(self, *exc: object) -> None:
        self._searcher.__exit__(*exc)

    def answer(
        self,
        query: str,
        sources: Sequence[SourceType] | None = None,
        categories: Sequence[int] | None = None,
        grades: Sequence[str] | None = None,
        top_k: int | None = None,
        effort: Effort | None = None,
    ) -> Answer:
        """The arguments are those of `Searcher.search`, and how much of the workflow runs.

        `effort` defaults to the configured level. A `top_k` of your own beats the level's.
        """
        level = self._settings.at(effort or self._settings.effort)
        filters = {
            "sources": sources,
            "categories": categories,
            "grades": grades,
            "top_k": top_k or level.search_top_k,
        }
        state: State = {"query": query, "filters": filters, "effort": level.effort}
        return graph.invoke(state, context=self._context)["answer"]


def answer(
    query: str,
    sources: Sequence[SourceType] | None = None,
    categories: Sequence[int] | None = None,
    grades: Sequence[str] | None = None,
    top_k: int | None = None,
    effort: Effort | None = None,
    *,
    settings: Settings | None = None,
) -> Answer:
    """One question. For many, keep an `Answerer` open."""
    with Answerer(settings) as answerer:
        return answerer.answer(query, sources, categories, grades, top_k, effort)

"""The entry point: run one question through the graph."""

from collections.abc import Iterator, Sequence

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph.build import graph
from sanad_agentic_rag.graph.guard import Guard, ToolCheck
from sanad_agentic_rag.graph.guard import build as build_guard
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
        guard: Guard | None = None,
        tool_check: ToolCheck | None = None,
    ) -> None:
        settings = settings or Settings()
        self._settings = settings
        self._searcher = searcher or Searcher(settings)
        # What the settings turn on, unless the caller brings its own, as a test does.
        built = build_guard(settings) if guard is None and tool_check is None else (None, None)
        self._context = Context(
            settings,
            self._searcher,
            router or settings_router(settings),
            chat or settings_chat(settings),
            agent or settings_tool_chat(settings),
            guard=guard or built[0],
            tool_check=tool_check or built[1],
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
        state = self._start(query, sources, categories, grades, top_k, effort)
        return graph.invoke(state, context=self._context)["answer"]

    def stream(
        self,
        query: str,
        sources: Sequence[SourceType] | None = None,
        categories: Sequence[int] | None = None,
        grades: Sequence[str] | None = None,
        top_k: int | None = None,
        effort: Effort | None = None,
    ) -> Iterator[dict]:
        """The same run as `answer`, step by step as it happens.

        Each step is a dict with a `step` name. The last is `{"step": "answer", "answer": Answer}`.
        No step before it carries source text. Queries and reasons in the steps were written by a
        model: they show what is being searched and are not evidence.
        """
        state = self._start(query, sources, categories, grades, top_k, effort)
        for mode, data in graph.stream(
            state, context=self._context, stream_mode=["updates", "custom"]
        ):
            if mode == "custom":
                yield data
                continue
            for node, update in data.items():
                if step := _step(node, update or {}):
                    yield step

    def _start(self, query, sources, categories, grades, top_k, effort) -> State:
        level = self._settings.at(effort or self._settings.effort)
        filters = {
            "sources": sources,
            "categories": categories,
            "grades": grades,
            "top_k": top_k or level.search_top_k,
        }
        return {"query": query, "filters": filters, "effort": level.effort}


def _step(node: str, update: dict) -> dict | None:
    """What a finished node is worth telling a watcher, if anything."""
    if node == "route":
        return {"step": "route", "route": update["route"], "confidence": update["confidence"]}
    if node == "planner":
        return {"step": "plan", "queries": update["plan"]}
    if node in ("quran_researcher", "hadith_researcher"):
        [found] = update["findings"]
        return {
            "step": "research",
            "source": found.source,
            "round": found.round,
            "status": found.status,
            "selected": len(found.selected),
        }
    if node == "quick_search":
        return {"step": "search", "found": {f.source: len(f.selected) for f in update["findings"]}}
    if node == "reviewer" and update.get("reviewed"):
        return {
            "step": "review",
            "enough": update["review_enough"],
            "failed": update["review_failed"],
            "followups": [f.model_dump(mode="json") for f in update["pending"]],
        }
    if node == "assemble":
        return {"step": "answer", "answer": update["answer"]}
    return None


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

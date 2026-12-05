"""The answering graph: retrieve, select (one retry), assemble.

The model only ever returns labels and a status. Every text in an `Answer` comes from the store.
Reference and phrase lookups are answered without a model.
"""

from collections.abc import Sequence
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from sanad_agentic_rag.answer import prompts
from sanad_agentic_rag.answer.model import Chat, Selection, openai_chat, selection_format
from sanad_agentic_rag.answer.validate import check_selection
from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.models import (
    Answer,
    AnswerStatus,
    HadithResult,
    QuranResult,
    SearchMode,
    SearchResults,
    SourceType,
)
from sanad_agentic_rag.search.query import Searcher

ATTEMPTS = 2

Evidence = dict[str, QuranResult | HadithResult]
"""Per-request labels to results. A model cannot name a record that is not in here."""


class State(TypedDict, total=False):
    query: str
    filters: dict
    found: SearchResults
    evidence: Evidence
    messages: list[dict]
    selection: Selection | None
    attempts: int
    prompt_tokens: int
    completion_tokens: int
    answer: Answer


class Answerer:
    """Holds what is reused between questions. Close it, or use it in a `with` block."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        searcher: Searcher | None = None,
        chat: Chat | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self._searcher = searcher or Searcher(self.settings)
        self._chat = chat
        self._graph = self._build()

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
    ) -> Answer:
        """The arguments are those of `Searcher.search`."""
        filters = {
            "sources": sources,
            "categories": categories,
            "grades": grades,
            "top_k": top_k,
        }
        state: State = {
            "query": query,
            "filters": filters,
            "attempts": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
        }
        return self._graph.invoke(state)["answer"]

    def _build(self):
        graph = StateGraph(State)
        graph.add_node("retrieve", self._retrieve)
        graph.add_node("select", self._select)
        graph.add_node("assemble", self._assemble)
        graph.add_edge(START, "retrieve")
        graph.add_conditional_edges(
            "retrieve",
            lambda state: "select" if state["evidence"] else "assemble",
            ["select", "assemble"],
        )
        graph.add_conditional_edges(
            "select",
            lambda state: (
                "assemble" if state["selection"] or state["attempts"] >= ATTEMPTS else "select"
            ),
            ["select", "assemble"],
        )
        graph.add_edge("assemble", END)
        return graph.compile()

    def _retrieve(self, state: State) -> State:
        found = self._searcher.search(state["query"], **state["filters"])
        if found.mode is not SearchMode.HYBRID:
            return {"found": found, "evidence": {}}
        evidence: Evidence = {f"A{n}": result for n, result in enumerate(found.ayat, 1)}
        evidence |= {f"H{n}": result for n, result in enumerate(found.hadith, 1)}
        listing = "\n\n".join(self._entry(label, result) for label, result in evidence.items())
        user = prompts.SELECT_USER.format(question=found.query, evidence=listing)
        messages = [
            {"role": "system", "content": prompts.SELECT_SYSTEM},
            {"role": "user", "content": user},
        ]
        return {"found": found, "evidence": evidence, "messages": messages}

    def _entry(self, label: str, result: QuranResult | HadithResult) -> str:
        lines = [f"[{label}] {self._searcher.model_text(result)}"]
        if isinstance(result, HadithResult):
            # A missing grade or attribution is left out, never filled in.
            if result.grade:
                lines.append(prompts.EVIDENCE_GRADE.format(grade=result.grade))
            if result.attribution:
                lines.append(prompts.EVIDENCE_ATTRIBUTION.format(attribution=result.attribution))
        return "\n".join(lines)

    def _model(self) -> Chat:
        if self._chat is None:
            key = self.settings.chat_api_key
            if not key:
                raise ValueError("SANAD_CHAT_API_KEY is not set")
            self._chat = openai_chat(self.settings.chat_base_url, key.get_secret_value())
        return self._chat

    def _select(self, state: State) -> State:
        labels = list(state["evidence"])
        reply = self._model()(self.settings.chat_model, state["messages"], selection_format(labels))
        update: State = {
            "attempts": state["attempts"] + 1,
            "prompt_tokens": state["prompt_tokens"] + reply.prompt_tokens,
            "completion_tokens": state["completion_tokens"] + reply.completion_tokens,
        }
        try:
            update["selection"] = check_selection(reply.content, labels)
        except ValueError as error:
            update["selection"] = None
            update["messages"] = [
                *state["messages"],
                {"role": "assistant", "content": reply.content},
                {"role": "user", "content": prompts.RETRY.format(error=error)},
            ]
        return update

    def _assemble(self, state: State) -> State:
        found, evidence = state["found"], state["evidence"]
        selection = state.get("selection")
        ayat, hadith = found.ayat, found.hadith
        if not evidence:
            # A lookup is its own answer; an empty search has nothing to offer.
            status = AnswerStatus.ANSWERED if ayat or hadith else AnswerStatus.INSUFFICIENT
        elif selection is None:
            status = AnswerStatus.FAILED
        else:
            status = AnswerStatus(selection.status)
            chosen = [evidence[label] for label in selection.selected]
            ayat = [r for r in chosen if isinstance(r, QuranResult)]
            hadith = [r for r in chosen if isinstance(r, HadithResult)]
        messages = {
            AnswerStatus.INSUFFICIENT: prompts.INSUFFICIENT_MESSAGE,
            AnswerStatus.RULING: prompts.RULING_MESSAGE,
            AnswerStatus.FAILED: prompts.FAILED_MESSAGE,
        }
        return {
            "answer": Answer(
                query=found.query,
                status=status,
                mode=found.mode,
                exact_match=found.exact_match,
                message=messages.get(status),
                ayat=ayat,
                hadith=hadith,
                retrieved=[*found.ayat, *found.hadith],
                model=self.settings.chat_model if state["attempts"] else None,
                attempts=state["attempts"],
                prompt_tokens=state["prompt_tokens"],
                completion_tokens=state["completion_tokens"],
            )
        }


def answer(
    query: str,
    sources: Sequence[SourceType] | None = None,
    categories: Sequence[int] | None = None,
    grades: Sequence[str] | None = None,
    top_k: int | None = None,
    *,
    settings: Settings | None = None,
) -> Answer:
    """One question. For many, keep an `Answerer` open."""
    with Answerer(settings) as answerer:
        return answerer.answer(query, sources, categories, grades, top_k)

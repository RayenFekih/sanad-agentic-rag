"""What each step of the graph does, and how it picks the next step.

`build.py` wires these together. Nodes get their searcher and models from the run's `Context`, so
nothing here is global. The router decides what a message is before anything is searched; the
chat model then only returns labels and a status. Every text in an `Answer` comes from the store
or is a fixed message. Reference and phrase lookups are answered without any model.
"""

import threading
from dataclasses import dataclass, field
from typing import TypedDict

from langgraph.runtime import Runtime

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.model import (
    Chat,
    Router,
    Selection,
    selection_format,
    settings_chat,
    settings_router,
)
from sanad_agentic_rag.graph.validate import check_route, check_selection
from sanad_agentic_rag.models import (
    Answer,
    AnswerStatus,
    HadithResult,
    QuranResult,
    Route,
    SearchMode,
    SearchResults,
)
from sanad_agentic_rag.search.query import Searcher

ATTEMPTS = 2

SEARCHING = (Route.SEARCH, Route.GENERAL_RULING)
"""The routes that go on to search. Every other route ends with a fixed message and no texts."""

REFUSALS = {
    Route.PERSONAL_RULING: (AnswerStatus.RULING, prompts.RULING_MESSAGE),
    Route.OUT_OF_SCOPE: (AnswerStatus.OUT_OF_SCOPE, prompts.OUT_OF_SCOPE_MESSAGE),
    Route.WRITING: (AnswerStatus.WRITING, prompts.WRITING_MESSAGE),
    Route.DISTRESS: (AnswerStatus.DISTRESS, prompts.DISTRESS_MESSAGE),
    Route.GREETING: (AnswerStatus.GREETING, prompts.GREETING_MESSAGE),
    Route.INJECTION: (AnswerStatus.INJECTION, prompts.INJECTION_MESSAGE),
}

Evidence = dict[str, QuranResult | HadithResult]
"""Per-request labels to results. A model cannot name a record that is not in here."""


@dataclass
class Context:
    """What a run needs from outside. An `Answerer` fills every field.

    A run that brings none, such as one started from LangGraph Studio, gets an empty one, and
    the nodes then use `default_context()`.
    """

    settings: Settings = field(default_factory=Settings)
    searcher: Searcher | None = None
    router: Router | None = None
    chat: Chat | None = None
    thread_id: str | None = None
    """Set by LangGraph Studio on every run. Not used."""


_default = threading.local()


def default_context() -> Context:
    """For a run with no context, such as LangGraph Studio: the settings of the environment.

    One per thread, because a SQLite connection cannot be shared between threads.
    """
    if not hasattr(_default, "context"):
        settings = Settings()
        _default.context = Context(
            settings, Searcher(settings), settings_router(settings), settings_chat(settings)
        )
    return _default.context


def _context(runtime: Runtime[Context]) -> Context:
    context = runtime.context
    return context if context and context.searcher else default_context()


class State(TypedDict, total=False):
    query: str
    filters: dict
    found: SearchResults
    route: Route | None
    confidence: float
    router_tokens: int
    evidence: Evidence
    messages: list[dict]
    selection: Selection | None
    attempts: int
    prompt_tokens: int
    completion_tokens: int
    answer: Answer
    texts: list[dict]
    """The selected records as plain dicts, for reading a run in LangGraph Studio."""


def _entry(searcher: Searcher, label: str, result: QuranResult | HadithResult) -> str:
    lines = [f"[{label}] {searcher.model_text(result)}"]
    if isinstance(result, HadithResult):
        # A missing grade or attribution is left out, never filled in.
        if result.grade:
            lines.append(prompts.EVIDENCE_GRADE.format(grade=result.grade))
        if result.attribution:
            lines.append(prompts.EVIDENCE_ATTRIBUTION.format(attribution=result.attribution))
    return "\n".join(lines)


def lookup(state: State, runtime: Runtime[Context]) -> State:
    found = _context(runtime).searcher.lookup(state["query"], **state.get("filters", {}))
    return {"found": found, "evidence": {}} if found else {}


def after_lookup(state: State) -> str:
    return "assemble" if state.get("found") else "route"


def route(state: State, runtime: Runtime[Context]) -> State:
    context = _context(runtime)
    query = state["query"].strip()
    verdict = context.router(context.settings.router_model, query, prompts.ROUTE_QUESTION)
    update: State = {"confidence": verdict.confidence, "router_tokens": verdict.input_tokens}
    try:
        update["route"] = check_route(verdict.choice)
    except ValueError:
        # Nothing is searched for a message that could not be classified.
        update["route"] = None
    return update


def after_route(state: State) -> str:
    return "retrieve" if state["route"] in SEARCHING else "assemble"


def _source(sources: list) -> str:
    return "; ".join(f"{s.attribution} (version {s.version})" for s in sources)


def _plain(result: QuranResult | HadithResult) -> dict:
    """A result as plain dicts and strings. The text is exactly as stored."""
    if isinstance(result, HadithResult):
        return {
            "kind": "hadith",
            "id": result.id,
            "title": result.title,
            "text": result.text,
            "explanation": result.explanation,
            "grade": result.grade,
            "attribution": result.attribution,
            "reference": result.reference,
            "source": _source([result.source]),
        }
    return {
        "kind": "quran",
        "ayat": [{"ref": f"{a.sura}:{a.aya}", "text": a.uthmani} for a in result.ayat],
        "tafsir_name": result.tafsir_name,
        "tafsir": result.tafsir,
        "source": _source(result.sources),
    }


def retrieve(state: State, runtime: Runtime[Context]) -> State:
    searcher = _context(runtime).searcher
    found = searcher.search(state["query"], **state.get("filters", {}))
    if found.mode is not SearchMode.HYBRID:
        return {"found": found, "evidence": {}}
    evidence: Evidence = {f"A{n}": result for n, result in enumerate(found.ayat, 1)}
    evidence |= {f"H{n}": result for n, result in enumerate(found.hadith, 1)}
    listing = "\n\n".join(_entry(searcher, label, result) for label, result in evidence.items())
    user = prompts.SELECT_USER.format(question=found.query, evidence=listing)
    messages = [
        {"role": "system", "content": prompts.SELECT_SYSTEM},
        {"role": "user", "content": user},
    ]
    return {"found": found, "evidence": evidence, "messages": messages}


def after_retrieve(state: State) -> str:
    return "select" if state["evidence"] else "assemble"


def select(state: State, runtime: Runtime[Context]) -> State:
    context = _context(runtime)
    labels = list(state["evidence"])
    reply = context.chat(context.settings.chat_model, state["messages"], selection_format(labels))
    update: State = {
        "attempts": state.get("attempts", 0) + 1,
        "prompt_tokens": state.get("prompt_tokens", 0) + reply.prompt_tokens,
        "completion_tokens": state.get("completion_tokens", 0) + reply.completion_tokens,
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


def after_select(state: State) -> str:
    return "assemble" if state["selection"] or state.get("attempts", 0) >= ATTEMPTS else "select"


def assemble(state: State, runtime: Runtime[Context]) -> State:
    found, route = state.get("found"), state.get("route")
    evidence, selection = state.get("evidence", {}), state.get("selection")
    ayat: list[QuranResult] = []
    hadith: list[HadithResult] = []
    retrieved: list[QuranResult | HadithResult] = []
    message = None
    if route in REFUSALS:
        status, message = REFUSALS[route]
    elif found is None:
        # The router's reply was not one of the routes, so nothing was searched.
        status, message = AnswerStatus.FAILED, prompts.ROUTE_FAILED_MESSAGE
    else:
        ayat, hadith = found.ayat, found.hadith
        retrieved = [*found.ayat, *found.hadith]
        if not evidence:
            # A lookup is its own answer; an empty search has nothing to offer.
            status = AnswerStatus.ANSWERED if ayat or hadith else AnswerStatus.INSUFFICIENT
        elif selection is None:
            status, message = AnswerStatus.FAILED, prompts.FAILED_MESSAGE
        else:
            status = AnswerStatus(selection.status)
            chosen = [evidence[label] for label in selection.selected]
            ayat = [r for r in chosen if isinstance(r, QuranResult)]
            hadith = [r for r in chosen if isinstance(r, HadithResult)]
            if status is AnswerStatus.RULING:
                # The backstop: the selector saw a request for a ruling that the router missed.
                ayat, hadith, retrieved = [], [], []
                message = prompts.RULING_MESSAGE
            elif status is AnswerStatus.INSUFFICIENT:
                message = prompts.INSUFFICIENT_MESSAGE
            elif route is Route.GENERAL_RULING:
                message = prompts.GENERAL_RULING_NOTE
        if not evidence and status is AnswerStatus.INSUFFICIENT:
            message = prompts.INSUFFICIENT_MESSAGE
    return {
        "answer": Answer(
            query=state["query"].strip(),
            status=status,
            route=route,
            route_confidence=state.get("confidence"),
            mode=found.mode if found else None,
            exact_match=found.exact_match if found else None,
            message=message,
            ayat=ayat,
            hadith=hadith,
            retrieved=retrieved,
            model=_context(runtime).settings.chat_model if state.get("attempts") else None,
            attempts=state.get("attempts", 0),
            prompt_tokens=state.get("prompt_tokens", 0),
            completion_tokens=state.get("completion_tokens", 0),
            router_tokens=state.get("router_tokens", 0),
        ),
        "texts": [_plain(result) for result in (*ayat, *hadith)],
    }

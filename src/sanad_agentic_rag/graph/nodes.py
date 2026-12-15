"""What each step of the graph does, and how it picks the next step.

`build.py` wires these together. Nodes get their searcher and models from the run's `Context`, so
nothing here is global. The router decides what a message is before anything is searched; the
planner then writes search queries, and one researcher per source returns labels and a status.
The reviewer reads both and may send researchers back for one more search each. Every text in an
`Answer` comes from the store or is a fixed message. Reference and phrase lookups are answered
without any model. At `minimal` effort no chat model is used either: each source is searched once
and the results are listed as unreviewed.
"""

import operator
import threading
from dataclasses import dataclass, field
from typing import Annotated, TypedDict

from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import Send

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.grades import prefer_authentic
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
from sanad_agentic_rag.graph.research import Findings, combine, make_plan, research
from sanad_agentic_rag.graph.review import review
from sanad_agentic_rag.graph.validate import check_route
from sanad_agentic_rag.models import (
    Answer,
    AnswerStatus,
    Effort,
    FollowUp,
    HadithResult,
    QuranResult,
    Review,
    Route,
    SearchMode,
    SearchResults,
    SourceType,
    ToolUse,
)
from sanad_agentic_rag.search.query import Searcher, is_quoted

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
    agent: ToolChat | None = None
    thread_id: str | None = None
    """Set by LangGraph Studio on every run. Not used."""
    guard: Guard | None = None
    """Reads a message before the router. None: only the router screens."""
    tool_check: ToolCheck | None = None
    """Checks an agent's tool calls before they run. None: the researcher's own checks only."""
    _resolved: dict[Effort, Settings] = field(default_factory=dict, repr=False)

    def settings_for(self, effort: Effort | None) -> Settings:
        """The settings at an effort level; the configured level if there is none."""
        effort = effort or self.settings.effort
        if effort not in self._resolved:
            self._resolved[effort] = self.settings.at(effort)
        return self._resolved[effort]


_default = threading.local()


def default_context() -> Context:
    """For a run with no context, such as LangGraph Studio: the settings of the environment.

    One per thread, because a SQLite connection cannot be shared between threads.
    """
    if not hasattr(_default, "context"):
        settings = Settings()
        guard, tool_check = build_guard(settings)
        _default.context = Context(
            settings,
            Searcher(settings),
            settings_router(settings),
            settings_chat(settings),
            settings_tool_chat(settings),
            guard=guard,
            tool_check=tool_check,
        )
    return _default.context


def _context(runtime: Runtime[Context]) -> Context:
    context = runtime.context
    return context if context and context.searcher else default_context()


class State(TypedDict, total=False):
    query: str
    effort: Effort
    """How much of the workflow runs. Absent: the configured level."""
    filters: dict
    found: SearchResults
    route: Route | None
    confidence: float
    router_tokens: int
    plan: dict[SourceType, list[str]]
    planner_prompt_tokens: int
    planner_completion_tokens: int
    findings: Annotated[list[Findings], operator.add]
    """One per research run, over all rounds. They run in parallel, so they are added up."""
    round: int
    """Rounds of follow-ups sent so far."""
    pending: list[FollowUp]
    """The follow-ups of the round about to start. Empty when the reviewer is done."""
    followups: Annotated[list[FollowUp], operator.add]
    """Every follow-up sent, over all rounds."""
    reviewed: bool
    review_enough: bool
    review_failed: bool
    review_prompt_tokens: int
    review_completion_tokens: int
    answer: Answer
    texts: list[dict]
    """The selected records as plain dicts, for reading a run in LangGraph Studio."""


class Task(TypedDict):
    """What one researcher is started with."""

    query: str
    filters: dict
    source: SourceType
    queries: list[str]
    token_budget: int
    reason: str
    round: int
    effort: Effort


def lookup(state: State, runtime: Runtime[Context]) -> State:
    found = _context(runtime).searcher.lookup(state["query"], **state.get("filters", {}))
    return {"found": found} if found else {}


def after_lookup(state: State) -> str:
    return "assemble" if state.get("found") else "route"


def route(state: State, runtime: Runtime[Context]) -> State:
    context = _context(runtime)
    query = state["query"].strip()
    update: State = {}
    if context.guard:
        # A screen runs first. A message it stops is never sent to the router or searched.
        screened = context.guard(query)
        if screened.blocked:
            return {"route": Route.INJECTION, "confidence": 1.0, "router_tokens": 0}
        if screened.text:
            # Masked: the router, the planner and the researchers all read this one.
            query = screened.text
            update["query"] = query
    verdict = context.router(context.settings.router_model, query, prompts.ROUTE_QUESTION)
    update |= {"confidence": verdict.confidence, "router_tokens": verdict.input_tokens}
    try:
        update["route"] = check_route(verdict.choice)
    except ValueError:
        # Nothing is searched for a message that could not be classified.
        update["route"] = None
    return update


def after_route(state: State, runtime: Runtime[Context]) -> str:
    if state["route"] not in SEARCHING:
        return "assemble"
    effort = _context(runtime).settings_for(state.get("effort")).effort
    return "quick_search" if effort is Effort.MINIMAL else "plan"


def quick_search(state: State, runtime: Runtime[Context]) -> State:
    """Minimal effort: search each allowed source once with the question, and no chat model.

    Nothing is judged. The hadith are put in grade order, one per narration, as after a researcher.
    """
    searcher = _context(runtime).searcher
    filters = dict(state.get("filters", {}))
    findings = []
    for source in [SourceType(s) for s in filters.pop("sources", None) or SourceType]:
        found = searcher.search(state["query"].strip(), sources=[source], **filters)
        results = list(found.ayat if source is SourceType.QURAN else found.hadith)
        selected = results
        if source is SourceType.HADITH:
            selected = prefer_authentic(results, results)
        status = AnswerStatus.ANSWERED if results else AnswerStatus.INSUFFICIENT
        findings.append(
            Findings(source=source, status=status, selected=selected, retrieved=results)
        )
    return {"findings": findings}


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


def plan(state: State, runtime: Runtime[Context]) -> State:
    context = _context(runtime)
    # The first round starts a researcher for every source the caller allows.
    sources = [SourceType(s) for s in state.get("filters", {}).get("sources") or SourceType]
    settings = context.settings_for(state.get("effort"))
    queries, reply = make_plan(context.chat, settings, state["query"], sources)
    return {
        "plan": queries,
        "planner_prompt_tokens": reply.prompt_tokens if reply else 0,
        "planner_completion_tokens": reply.completion_tokens if reply else 0,
    }


def after_plan(state: State, runtime: Runtime[Context]) -> list[Send]:
    """One researcher for each source in the plan, run in parallel."""
    settings = _context(runtime).settings_for(state.get("effort"))
    budget = settings.research_token_budget // len(state["plan"])
    return [
        Send(
            f"{source}_researcher",
            Task(
                query=state["query"],
                filters=state.get("filters", {}),
                source=source,
                queries=queries,
                token_budget=budget,
                reason="",
                round=0,
                effort=settings.effort,
            ),
        )
        for source, queries in state["plan"].items()
    ]


def researcher(task: Task, runtime: Runtime[Context]) -> State:
    context = _context(runtime)
    settings = context.settings_for(task["effort"])
    given = {name: value for name, value in task.items() if name != "effort"}
    # Read by `Answerer.stream`; nothing listens in an ordinary run.
    write = get_stream_writer()
    run = {"source": task["source"], "round": task["round"]}
    write({"step": "research_started", **run, "queries": task["queries"]})

    def on_tool(use: ToolUse) -> None:
        write({"step": "tool", **run, "name": use.name, "arguments": use.arguments})

    found = research(
        context.agent,
        context.searcher,
        settings,
        **given,
        on_tool=on_tool,
        tool_check=context.tool_check,
    )
    return {"findings": [found]}


def reviewer(state: State, runtime: Runtime[Context]) -> State:
    """Ask for more searching, if the reviewer wants it and the rounds allow."""
    context = _context(runtime)
    settings = context.settings_for(state.get("effort"))
    rounds = state.get("round", 0)
    if not settings.review_enabled or rounds >= settings.review_max_rounds:
        return {"pending": []}
    allowed = [SourceType(s) for s in state.get("filters", {}).get("sources") or SourceType]
    tried = {source: list(queries) for source, queries in state["plan"].items()}
    for followup in state.get("followups", []):
        tried.setdefault(followup.source, []).append(followup.query)
    reviewed = review(
        context.chat,
        context.searcher,
        settings,
        state["query"],
        combine(state["findings"]),
        tried,
        allowed,
    )
    if reviewed is None:
        return {"pending": []}
    return {
        "pending": reviewed.followups,
        "followups": reviewed.followups,
        "round": rounds + bool(reviewed.followups),
        "reviewed": True,
        "review_enough": not reviewed.failed and not reviewed.followups,
        "review_failed": reviewed.failed,
        "review_prompt_tokens": state.get("review_prompt_tokens", 0) + reviewed.prompt_tokens,
        "review_completion_tokens": (
            state.get("review_completion_tokens", 0) + reviewed.completion_tokens
        ),
    }


def after_review(state: State, runtime: Runtime[Context]) -> list[Send] | str:
    """One researcher run for each follow-up, in parallel, or the end of the research."""
    pending = state.get("pending")
    if not pending:
        return "assemble"
    settings = _context(runtime).settings_for(state.get("effort"))
    budget = settings.review_token_budget // len(pending)
    return [
        Send(
            f"{followup.source}_researcher",
            Task(
                query=state["query"],
                filters=state.get("filters", {}),
                source=followup.source,
                queries=[followup.query],
                token_budget=budget,
                reason=followup.reason,
                round=state["round"],
                effort=settings.effort,
            ),
        )
        for followup in pending
    ]


def _merge(findings: list[Findings]) -> tuple[AnswerStatus, str | None]:
    """One status, with its message, from the researchers' statuses."""
    statuses = {f.status for f in findings}
    if AnswerStatus.RULING in statuses:
        return AnswerStatus.RULING, prompts.RULING_MESSAGE
    if AnswerStatus.ANSWERED in statuses:
        return AnswerStatus.ANSWERED, None
    if statuses == {AnswerStatus.INSUFFICIENT}:
        return AnswerStatus.INSUFFICIENT, prompts.INSUFFICIENT_MESSAGE
    if statuses == {AnswerStatus.FAILED}:
        return AnswerStatus.FAILED, prompts.FAILED_MESSAGE
    return AnswerStatus.FAILED, prompts.PARTIAL_FAILED_MESSAGE


def assemble(state: State, runtime: Runtime[Context]) -> State:
    found, route = state.get("found"), state.get("route")
    runs = state.get("findings", [])
    findings = combine(runs)
    results: list[QuranResult | HadithResult] = []
    retrieved: list[QuranResult | HadithResult] = []
    mode = exact_match = message = None
    effort = _context(runtime).settings_for(state.get("effort")).effort
    if route in REFUSALS:
        status, message = REFUSALS[route]
    elif findings:
        mode = SearchMode.HYBRID
        # A quoted phrase that the lookup did not find.
        exact_match = False if is_quoted(state["query"]) else None
        status, message = _merge(findings)
        retrieved = [r for f in findings for r in f.retrieved]
        if status is AnswerStatus.ANSWERED:
            results = [r for f in findings if f.status is status for r in f.selected]
            notes = []
            if effort is Effort.MINIMAL:
                notes.append(prompts.UNREVIEWED_NOTE)
            if route is Route.GENERAL_RULING:
                notes.append(prompts.GENERAL_RULING_NOTE)
            message = " ".join(notes) or None
        elif status is AnswerStatus.RULING:
            # The backstop: a researcher saw a request for a ruling that the router missed.
            retrieved = []
        elif message == prompts.FAILED_MESSAGE:
            # No source was reviewed, so what was found is shown as unreviewed.
            results = retrieved
    elif found is None:
        # The router's reply was not one of the routes, so nothing was searched.
        status, message = AnswerStatus.FAILED, prompts.ROUTE_FAILED_MESSAGE
    else:
        # A lookup is its own answer.
        mode, exact_match = found.mode, found.exact_match
        results = retrieved = [*found.ayat, *found.hadith]
        status = AnswerStatus.ANSWERED if results else AnswerStatus.INSUFFICIENT
        message = None if results else prompts.INSUFFICIENT_MESSAGE
    ayat = [r for r in results if isinstance(r, QuranResult)]
    hadith = [r for r in results if isinstance(r, HadithResult)]
    planned = state.get("planner_prompt_tokens", 0), state.get("planner_completion_tokens", 0)
    reviewing = (
        state.get("review_prompt_tokens", 0),
        state.get("review_completion_tokens", 0),
    )
    first = [r for f in runs if not f.round for r in f.retrieved]
    later: list[QuranResult | HadithResult] = []
    for run in runs:
        later += [r for r in run.retrieved if run.round and r not in first and r not in later]
    review_record = None
    if state.get("reviewed"):
        review_record = Review(
            enough=state.get("review_enough", False),
            followups=state.get("followups", []),
            rounds=state.get("round", 0),
            failed=state.get("review_failed", False),
            tokens=sum(reviewing),
        )
    return {
        "answer": Answer(
            query=state["query"].strip(),
            status=status,
            route=route,
            route_confidence=state.get("confidence"),
            mode=mode,
            exact_match=exact_match,
            message=message,
            ayat=ayat,
            hadith=hadith,
            retrieved=retrieved,
            model=_context(runtime).settings.chat_model if any(f.turns for f in findings) else None,
            plan=state.get("plan", {}),
            tool_calls=[use for f in findings for use in f.tool_calls],
            turns=sum(f.turns for f in findings),
            retries=sum(f.retries for f in findings),
            prompt_tokens=planned[0] + reviewing[0] + sum(f.prompt_tokens for f in findings),
            completion_tokens=planned[1]
            + reviewing[1]
            + sum(f.completion_tokens for f in findings),
            planner_tokens=sum(planned),
            effort=effort if route else None,
            review=review_record,
            followup_retrieved=later if retrieved else [],
            router_tokens=state.get("router_tokens", 0),
        ),
        "texts": [_plain(result) for result in (*ayat, *hadith)],
    }

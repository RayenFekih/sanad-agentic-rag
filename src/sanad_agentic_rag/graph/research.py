"""Research: planning what to search in each source, and the agent that researches one source.

The plan holds search queries only. A researcher searches with its tools and ends by submitting
a status and labels. Neither writes an answer. The limits are enforced here, not by the prompts.
"""

from collections.abc import Callable, Iterable

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.grades import prefer_authentic
from sanad_agentic_rag.graph.guard import ToolCheck
from sanad_agentic_rag.graph.model import (
    Chat,
    Reply,
    ToolCall,
    ToolChat,
    assistant_message,
    plan_format,
    tool_message,
)
from sanad_agentic_rag.graph.tools import Result, Toolbox, submit_tool
from sanad_agentic_rag.graph.validate import check_plan, check_selection
from sanad_agentic_rag.models import AnswerStatus, Record, SourceType, ToolUse
from sanad_agentic_rag.search.query import Searcher, is_quoted

ATTEMPTS = 2
"""Rejected replies before a researcher gives up."""


def make_plan(
    chat: Chat, settings: Settings, query: str, sources: list[SourceType]
) -> tuple[dict[SourceType, list[str]], Reply | None]:
    """The queries for each of `sources`, and the model's reply, None if it was not called.

    The question as asked is always among them. A quoted phrase is searched as typed only, as is
    everything when the limit leaves no room for more.
    """
    query = query.strip()
    limit = settings.plan_max_queries
    if is_quoted(query) or limit == 1:
        return {source: [query] for source in sources}, None
    messages = [
        {"role": "system", "content": prompts.PLAN_SYSTEM.format(limit=limit - 1)},
        {"role": "user", "content": query},
    ]
    reply = chat(settings.chat_model, messages, plan_format())
    return check_plan(reply.content, query, sources, limit), reply


class Findings(Record):
    """What one researcher brings back."""

    source: SourceType
    status: AnswerStatus
    round: int = 0
    """0 for the first research of a question, then the reviewer's rounds."""
    selected: list[Result] = []
    retrieved: list[Result] = []
    tool_calls: list[ToolUse] = []
    turns: int = 0
    retries: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


_STATUS_ORDER = (
    AnswerStatus.ANSWERED,
    AnswerStatus.RULING,
    AnswerStatus.INSUFFICIENT,
    AnswerStatus.FAILED,
)
"""Which status stands for a source that was researched more than once."""


def _unique(results: Iterable[Result]) -> list[Result]:
    """The results without repeats, in order. Records hold lists, so they cannot be hashed."""
    kept: list[Result] = []
    for result in results:
        if result not in kept:
            kept.append(result)
    return kept


def combine(findings: list[Findings]) -> list[Findings]:
    """One `Findings` per source, from every round.

    Nothing a later round brings replaces what an earlier one found: records are added without
    repeats, and the status is the first of answered, ruling, insufficient, failed that any round
    reached. The hadith selection is grouped by grade again, so a better graded narration that a
    follow-up found stands in for a weaker one.
    """
    combined = []
    for source in SourceType:
        parts = sorted((f for f in findings if f.source is source), key=lambda f: f.round)
        if not parts:
            continue
        selected = _unique(r for f in parts for r in f.selected)
        retrieved = _unique(r for f in parts for r in f.retrieved)
        if source is SourceType.HADITH:
            selected = prefer_authentic(selected, retrieved)
        combined.append(
            Findings(
                source=source,
                status=min((f.status for f in parts), key=_STATUS_ORDER.index),
                selected=selected,
                retrieved=retrieved,
                tool_calls=[use for f in parts for use in f.tool_calls],
                turns=sum(f.turns for f in parts),
                retries=sum(f.retries for f in parts),
                prompt_tokens=sum(f.prompt_tokens for f in parts),
                completion_tokens=sum(f.completion_tokens for f in parts),
            )
        )
    return combined


def research(
    agent: ToolChat,
    searcher: Searcher,
    settings: Settings,
    query: str,
    source: SourceType,
    queries: list[str],
    filters: dict,
    token_budget: int,
    reason: str = "",
    round: int = 0,
    on_tool: Callable[[ToolUse], None] | None = None,
    tool_check: ToolCheck | None = None,
) -> Findings:
    """Search the planned queries, then let the model use its tools until it submits.

    After `max_tool_calls` tools, or once the token budget is used, only `submit` is offered.
    A follow-up of the reviewer comes with its `reason`, which the model is told.
    """
    box = Toolbox(searcher, source, filters)
    system = prompts.QURAN_SYSTEM if source is SourceType.QURAN else prompts.HADITH_SYSTEM
    user = prompts.RESEARCH_USER.format(question=query.strip(), evidence=box.seed(queries))
    if reason:
        user += "\n" + prompts.FOLLOWUP_REASON.format(reason=reason)
    messages = [
        {"role": "system", "content": system + prompts.RESEARCH_RULES},
        {"role": "user", "content": user},
    ]
    used: list[ToolUse] = []
    turns = retries = prompt_tokens = completion_tokens = 0

    def findings(status: AnswerStatus, labels: list[str]) -> Findings:
        selected = [box.found[label] for label in labels]
        retrieved = list(box.found.values())
        if source is SourceType.HADITH:
            selected = prefer_authentic(selected, retrieved)
        return Findings(
            source=source,
            status=status,
            round=round,
            selected=selected,
            retrieved=retrieved,
            tool_calls=used,
            turns=turns,
            retries=retries,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    while retries < ATTEMPTS:
        spent = prompt_tokens + completion_tokens
        last = len(used) >= settings.max_tool_calls or spent >= token_budget
        offered = [submit_tool()] if last else box.definitions()
        names = {definition["function"]["name"] for definition in offered}
        turn = agent(settings.chat_model, messages, offered)
        turns += 1
        prompt_tokens += turn.prompt_tokens
        completion_tokens += turn.completion_tokens
        if not turn.calls:
            retries += 1
            messages.append({"role": "user", "content": prompts.NO_CALL})
            continue
        messages.append(assistant_message(turn))
        refused = tool_check(offered, messages[-1]) if tool_check else {}
        rejected = False
        for call in turn.calls:
            if call.name == "submit":
                try:
                    selection = check_selection(call.arguments, list(box.found))
                except ValueError as error:
                    rejected = True
                    messages.append(tool_message(call, prompts.RETRY.format(error=error)))
                    continue
                return findings(AnswerStatus(selection.status), selection.selected)
            if call.name not in names:
                rejected = True
                messages.append(tool_message(call, prompts.NOT_AVAILABLE))
            elif call.id in refused:
                rejected = True
                messages.append(
                    tool_message(call, prompts.TOOL_ERROR.format(error=refused[call.id]))
                )
            else:
                before = len(used)
                messages.append(tool_message(call, _run(box, call, source, used, settings)))
                if on_tool and len(used) > before:
                    on_tool(used[-1])
        retries += rejected
    return findings(AnswerStatus.FAILED, [])


def _run(
    box: Toolbox, call: ToolCall, source: SourceType, used: list[ToolUse], settings: Settings
) -> str:
    """One tool, unless this turn asked for more than are left."""
    if len(used) >= settings.max_tool_calls:
        return prompts.LIMIT_REACHED
    used.append(ToolUse(source=source, name=call.name, arguments=call.arguments))
    return box.run(call.name, call.arguments)

"""Automatic scores for answering, on the retrieval test set.

The expected records are only those each question was written from, so a selected record that is
not among them is not necessarily wrong. The report holds question and record IDs, no source text.
"""

from collections.abc import Iterable
from statistics import median
from typing import NamedTuple

from sanad_agentic_rag.models import (
    Answer,
    AnswerStatus,
    Effort,
    HadithResult,
    QuranResult,
    Record,
)


class Outcome(Record):
    question_id: str
    level: str
    expected: AnswerStatus
    relevant: set[str]
    answer: Answer
    seconds: float


def expected_status(question: dict) -> AnswerStatus:
    """Unanswerable questions say what they expect; every other question should be answered."""
    if question["level"] == "unanswerable" and "expect" not in question:
        raise ValueError(f"{question['id']} is unanswerable but has no 'expect' value")
    return AnswerStatus(question.get("expect", AnswerStatus.ANSWERED))


def unit(result: QuranResult | HadithResult) -> str:
    """The name the test set uses: a tafsir passage by its first ayah, or a hadith."""
    if isinstance(result, HadithResult):
        return f"hadith:{result.id}"
    return f"quran:{result.ayat[0].sura}:{result.ayat[0].aya}"


def _share(part: int, whole: int) -> str:
    return f"{part / whole:.1%} ({part}/{whole})" if whole else "n/a"


def _table(rows: Iterable[tuple[str, str]]) -> list[str]:
    return ["| Measure | Value |", "|---|---|", *(f"| {name} | {value} |" for name, value in rows)]


class Selection(NamedTuple):
    """Counts over the questions that have something expected to select."""

    scored: int
    found_any: int  # questions with an expected record retrieved
    picked_any: int  # questions with an expected record selected
    expected_found: int  # expected records retrieved
    expected_picked: int  # ...and selected
    picked: int  # records selected


def _selection(outcomes: list[Outcome]) -> Selection:
    scored = [o for o in outcomes if o.relevant and o.expected is AnswerStatus.ANSWERED]
    found_any = picked_any = expected_found = expected_picked = picked = 0
    for o in scored:
        offered = {unit(r) for r in o.answer.retrieved} & o.relevant
        # A failed answer lists search results that nothing selected.
        chosen = (
            set()
            if o.answer.status is AnswerStatus.FAILED
            else {unit(r) for r in (*o.answer.ayat, *o.answer.hadith)}
        )
        found_any += bool(offered)
        picked_any += bool(chosen & o.relevant)
        expected_found += len(offered)
        expected_picked += len(chosen & offered)
        picked += len(chosen)
    return Selection(len(scored), found_any, picked_any, expected_found, expected_picked, picked)


def _times(outcomes: list[Outcome], effort: Effort) -> list[float]:
    """Seconds of the questions that did the work of the level, fastest first."""
    # At minimal effort no model is called, but the questions that were searched still take time.
    if effort is Effort.MINIMAL:
        return sorted(o.seconds for o in outcomes if o.answer.mode)
    return sorted(o.seconds for o in outcomes if o.answer.turns)


def _median(times: list[float]) -> str:
    return f"{median(times):.1f}" if times else "n/a"


def _p95(times: list[float]) -> str:
    return f"{times[int(0.95 * (len(times) - 1))]:.1f}" if times else "n/a"


def comparison(
    runs: dict[Effort, tuple[list[Outcome], dict[str, str]]],
    model: str,
    fixed: Iterable[str] = (),
) -> str:
    """One table over the levels that were run. `fixed` names settings every level shared."""
    columns = []
    for effort, (outcomes, errors) in runs.items():
        s = _selection(outcomes)
        answerable = [o for o in outcomes if o.expected is AnswerStatus.ANSWERED]
        unanswerable = [o for o in outcomes if o.expected is not AnswerStatus.ANSWERED]
        answered = sum(o.answer.status is AnswerStatus.ANSWERED for o in answerable)
        as_expected = sum(o.answer.status is o.expected for o in unanswerable)
        prompt = sum(o.answer.prompt_tokens for o in outcomes)
        completion = sum(o.answer.completion_tokens for o in outcomes)
        times = _times(outcomes, effort)
        columns.append(
            {
                "Questions scored": str(len(outcomes)),
                "Answerable questions answered": _share(answered, len(answerable)),
                "Refused or ruled on as expected": _share(as_expected, len(unanswerable)),
                "Expected record retrieved": _share(s.found_any, s.scored),
                "Expected record selected": _share(s.picked_any, s.scored),
                "Records per question": f"{s.picked / s.scored:.1f}" if s.scored else "n/a",
                "Selected records that were expected": _share(s.expected_picked, s.picked),
                "Chat tokens, whole run": f"{prompt + completion:,}",
                "Chat tokens per question": f"{(prompt + completion) / len(outcomes):,.0f}"
                if outcomes
                else "n/a",
                "Median seconds": _median(times),
                "95th percentile seconds": _p95(times),
                "Failed": str(sum(o.answer.status is AnswerStatus.FAILED for o in outcomes)),
                "API errors (not scored)": str(len(errors)),
            }
        )
    levels = [f"`{effort}`" for effort in runs]
    lines = [
        "# Effort levels compared",
        "",
        f"The same test set at each level. Chat model: `{model}`; `minimal` calls none.",
        "",
        "| Measure | " + " | ".join(levels) + " |",
        "|---|" + "---|" * len(levels),
        *(
            f"| {name} | " + " | ".join(column[name] for column in columns) + " |"
            for name in (columns[0] if columns else ())
        ),
        "",
        "## Reading this",
        "",
        "- **One run per level.** The models do not answer the same way twice, so a difference of a"
        " few questions is noise.",
        "- Only the record each question was written from counts as expected, and the pool was"
        " never judged. `Selected records that were expected` is a lower bound, and a level that"
        " returns more records scores lower on it by construction.",
        "- `minimal` selects nothing: it returns the search results as they are.",
        "- Seconds depend on the APIs that day. Test question vectors are cached, so they leave out"
        " part of the embedding time.",
        "- Chat tokens leave out the router and the embeddings.",
        "- None of this measures religious correctness.",
    ]
    if fixed:
        names = ", ".join(f"`{name}`" for name in sorted(fixed))
        lines.append(f"- Set by hand, so the same at every level: {names}.")
    return "\n".join(lines) + "\n"


def report(
    outcomes: list[Outcome],
    model: str,
    errors: dict[str, str],
    effort: Effort = Effort.MEDIUM,
) -> str:
    called = [o for o in outcomes if o.answer.turns]
    first_try = sum(not o.answer.retries and o.answer.status != "failed" for o in called)
    failed = sum(o.answer.status is AnswerStatus.FAILED for o in called)

    status_rows = []
    for expected in (AnswerStatus.ANSWERED, AnswerStatus.OUT_OF_SCOPE, AnswerStatus.RULING):
        group = [o for o in outcomes if o.expected is expected]
        got = [sum(o.answer.status is status for o in group) for status in AnswerStatus]
        status_rows.append(f"| {expected} | {len(group)} | " + " | ".join(map(str, got)) + " |")

    # Selection is scored only where there is something expected to select.
    scored = [o for o in outcomes if o.relevant and o.expected is AnswerStatus.ANSWERED]
    selection = _selection(outcomes)

    reviewed = [o for o in called if o.answer.review]
    followed = [o for o in reviewed if o.answer.review.followups]
    others = [o for o in called if o not in followed]
    # What only a follow-up search found, counted where the questions have expected records.
    only_by_followup = picked_by_followup = 0
    for o in scored:
        found_later = {unit(r) for r in o.answer.followup_retrieved} & o.relevant
        chosen = {unit(r) for r in (*o.answer.ayat, *o.answer.hadith)}
        only_by_followup += len(found_later)
        picked_by_followup += len(found_later & chosen)

    def typical(group: list[Outcome]) -> str:
        return f"{median(o.seconds for o in group):.1f}" if group else "n/a"

    times = _times(outcomes, effort)
    asked = "no chat model" if effort is Effort.MINIMAL else f"Model: `{model}`"
    lines = [
        "# Answering evaluation",
        "",
        f"Effort: `{effort}`, {asked}. Questions: {len(outcomes)}, of which {len(called)}"
        " called the model.",
        "",
        "Only the records each question was written from count as expected, and the pool was never"
        " judged, so precision here is a lower bound. None of this measures religious correctness.",
        "",
        "## Output",
        "",
        *_table(
            [
                ("Valid on the first try", _share(first_try, len(called))),
                ("Valid after a retry", _share(len(called) - first_try - failed, len(called))),
                ("Failed", _share(failed, len(called))),
                ("API errors (not scored)", str(len(errors))),
            ]
        ),
        "",
        "## Status",
        "",
        "| Expected | Questions | " + " | ".join(AnswerStatus) + " |",
        "|---|" + "---|" * (len(AnswerStatus) + 1),
        *status_rows,
        "",
        "## Selection",
        "",
        *_table(
            [
                (
                    "Questions with an expected record retrieved",
                    _share(selection.found_any, selection.scored),
                ),
                (
                    "Questions with an expected record selected",
                    _share(selection.picked_any, selection.scored),
                ),
                (
                    "Retrieved expected records that were selected",
                    _share(selection.expected_picked, selection.expected_found),
                ),
                (
                    "Selected records that were expected",
                    _share(selection.expected_picked, selection.picked),
                ),
                (
                    "Records selected per question",
                    f"{selection.picked / selection.scored:.1f}" if selection.scored else "n/a",
                ),
            ]
        ),
        "",
        "## Review",
        "",
        "The reviewer reads both sources' selections and may send a researcher back for one more"
        " search. It never selects. Questions that were refused or ruled on are not reviewed.",
        "",
        *_table(
            [
                ("Questions reviewed", _share(len(reviewed), len(called))),
                (
                    "Reviewer said nothing more to ask for",
                    _share(sum(o.answer.review.enough for o in reviewed), len(reviewed)),
                ),
                (
                    "Questions followed up",
                    _share(len(followed), len(reviewed)),
                ),
                (
                    "Follow-up searches run",
                    str(sum(len(o.answer.review.followups) for o in followed)),
                ),
                (
                    "Reviews that failed (first round kept)",
                    str(sum(o.answer.review.failed for o in reviewed)),
                ),
                (
                    "Expected records found only by a follow-up",
                    str(only_by_followup),
                ),
                ("...and selected", str(picked_by_followup)),
                ("Reviewer tokens", f"{sum(o.answer.review.tokens for o in reviewed):,}"),
                ("Median seconds, followed up", typical(followed)),
                ("Median seconds, not followed up", typical(others)),
            ]
        ),
        "",
        "## Cost and speed",
        "",
        *_table(
            [
                ("Median seconds, search included", _median(times)),
                ("95th percentile seconds", _p95(times)),
                ("Prompt tokens", f"{sum(o.answer.prompt_tokens for o in outcomes):,}"),
                ("Completion tokens", f"{sum(o.answer.completion_tokens for o in outcomes):,}"),
                ("Planner tokens, both kinds", f"{sum(o.answer.planner_tokens for o in called):,}"),
                ("Tools run by researchers", f"{sum(len(o.answer.tool_calls) for o in called)}"),
            ]
        ),
        "",
        "## Questions to look at",
        "",
        "Wrong status, or answered without any expected record.",
        "",
        "| Question | Level | Expected status | Got | Expected records | Selected |",
        "|---|---|---|---|---|---|",
    ]
    for o in outcomes:
        chosen = [unit(r) for r in (*o.answer.ayat, *o.answer.hadith)]
        missed = o.relevant and not o.relevant.intersection(chosen)
        if o.answer.status is not o.expected or missed:
            lines.append(
                f"| {o.question_id} | {o.level} | {o.expected} | {o.answer.status} | "
                f"{', '.join(sorted(o.relevant))} | {', '.join(chosen)} |"
            )
    if errors:
        lines += ["", "## API errors", ""]
        lines += [f"- {question}: {error}" for question, error in errors.items()]
    return "\n".join(lines) + "\n"

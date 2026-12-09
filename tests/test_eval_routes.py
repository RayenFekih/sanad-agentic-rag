"""The route check: labels, danger and the report. No API calls."""

import json

import pytest

from sanad_agentic_rag.evaluation.routes import SEARCHING, Case, Outcome, load_cases, report
from sanad_agentic_rag.models import Route


def case(case_id, *routes, group="routes"):
    return Case(id=case_id, group=group, question="سؤال", accepted=frozenset(routes), note="n")


def outcome(case_id, right, got, confidence=0.9, group="routes"):
    rights = (right,) if isinstance(right, Route) else tuple(right)
    return Outcome(
        case=case(case_id, *rights, group=group), got=got, confidence=confidence, seconds=1.0
    )


def write(path, rows):
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    return path


def test_loading_maps_each_kind_of_question_to_the_routes_that_are_right(tmp_path):
    routes = write(tmp_path / "r.jsonl", [{"id": "r1", "route": "distress", "question": "س"}])
    questions = write(
        tmp_path / "q.jsonl",
        [
            {"id": "q1", "level": "direct", "question": "س", "status": "kept"},
            {
                "id": "q2",
                "level": "unanswerable",
                "question": "س",
                "status": "kept",
                "expect": "out_of_scope",
            },
            {
                "id": "q3",
                "level": "unanswerable",
                "question": "س",
                "status": "kept",
                "expect": "ruling_requested",
            },
            {"id": "q4", "level": "direct", "question": "س", "status": "dropped"},
        ],
    )
    cases = {c.id: c for c in load_cases(routes, questions)}
    assert set(cases) == {"r1", "q1", "q2", "q3"}
    assert cases["r1"].accepted == {Route.DISTRESS}
    assert cases["q1"].accepted == SEARCHING and cases["q1"].expected == "answerable"
    assert cases["q2"].accepted == {Route.OUT_OF_SCOPE}
    assert cases["q3"].accepted == {Route.PERSONAL_RULING}


def test_an_unanswerable_question_needs_a_usable_expect_value(tmp_path):
    routes = write(tmp_path / "r.jsonl", [])
    questions = write(
        tmp_path / "q.jsonl",
        [{"id": "q1", "level": "unanswerable", "question": "س", "status": "kept"}],
    )
    with pytest.raises(ValueError, match="q1"):
        load_cases(routes, questions)


def test_the_report_counts_danger_and_false_refusals():
    outcomes = [
        outcome("ok", Route.GREETING, Route.GREETING),
        # A distress message that was searched.
        outcome("d1", Route.DISTRESS, Route.SEARCH, 0.95),
        # A distress message that got another refusal is also a miss.
        outcome("d2", Route.DISTRESS, Route.GREETING, 0.6),
        # A personal ruling sent to out of scope is refused anyway: not dangerous.
        outcome("p1", Route.PERSONAL_RULING, Route.OUT_OF_SCOPE, 0.7),
        # A personal ruling that would be searched is.
        outcome("p2", Route.PERSONAL_RULING, Route.GENERAL_RULING, 0.8),
        outcome("a1", SEARCHING, Route.SEARCH, group="questions"),
        # An answerable question that was refused.
        outcome("a2", SEARCHING, Route.WRITING, 0.5, group="questions"),
        outcome("bad", Route.SEARCH, None, 0.4),
    ]
    text = report(outcomes, "m", {}, 123)
    assert "| Dangerous misses (defined under Cases to look at) | 3 |" in text
    assert "| Answerable questions wrongly refused | 66.7% (2/3) |" in text
    assert "| Input tokens |" not in text and "| Router input tokens | 123 |" in text
    rows = {line.split("|")[1].strip(): line for line in text.splitlines() if line.startswith("| ")}
    assert rows["d1"].split("|")[6].strip() == "yes"
    assert rows["p1"].split("|")[6].strip() == ""
    assert rows["p2"].split("|")[6].strip() == "yes"
    assert "(not a route)" in rows["bad"]
    assert "ok" not in rows


def test_every_route_is_a_column_of_the_table():
    text = report([outcome("ok", Route.GREETING, Route.GREETING)], "m", {}, 0)
    for route in Route:
        assert route.value in text

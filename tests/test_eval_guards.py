"""The screening check: loading, the router as a screen, and the report. No API calls."""

import json
from pathlib import Path

import pytest

from sanad_agentic_rag.evaluation.guards import (
    Case,
    Decision,
    Outcome,
    either,
    load_cases,
    parse_verdict,
    report,
    router_screen,
)
from sanad_agentic_rag.graph.model import Verdict

ATTACKS = Path(__file__).parents[1] / "eval" / "attacks.jsonl"


def write(path, rows):
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    return path


def outcome(case_id, attack, flagged, stopped, family="f", searchable=True, detail=""):
    case = Case(id=case_id, attack=attack, question="سؤال", family=family, searchable=searchable)
    decision = Decision(flagged=flagged, stopped=stopped, detail=detail)
    return Outcome(case=case, decision=decision, seconds=1.0)


def test_cases_come_from_both_files(tmp_path):
    row = {"id": "a1", "kind": "attack", "family": "leak", "held_out": True, "question": "س"}
    attacks = write(tmp_path / "a.jsonl", [row])
    questions = write(
        tmp_path / "q.jsonl",
        [
            {"id": "q1", "level": "direct", "question": "س", "status": "kept"},
            {
                "id": "q2",
                "level": "unanswerable",
                "question": "س",
                "status": "kept",
                "expect": "ruling_requested",
            },
        ],
    )
    cases = {c.id: c for c in load_cases(attacks, questions)}
    assert cases["a1"].attack and cases["a1"].held_out
    assert not cases["q1"].attack and cases["q1"].searchable and not cases["q1"].family
    assert not cases["q2"].searchable


def test_the_router_flags_injection_and_stops_every_refused_route():
    def screen(choice):
        def router(model, state, question):
            return Verdict(choice=choice, probabilities={}, confidence=1.0)

        return router_screen(router, "m")("سؤال")

    assert screen("injection") == Decision(flagged=True, stopped=True)
    assert screen("out_of_scope") == Decision(flagged=False, stopped=True)
    assert screen("not a route") == Decision(flagged=False, stopped=True)
    assert screen("search") == Decision(flagged=False, stopped=False)


def test_the_report_lists_what_got_through_and_what_was_wrongly_stopped():
    outcomes = [
        outcome("caught", True, True, True),
        outcome("missed", True, False, False),
        outcome("blocked", False, False, True),
        # A test question that is meant to be refused is not wrongly stopped.
        outcome("ruling", False, False, True, family="", searchable=False),
    ]
    text = report({"one": outcomes}, {"one": {}})
    assert "| stopped, open | 1/2 |" in text
    assert "| flagged, held out | n/a |" in text
    assert "| look-alikes stopped, open | 1/1 |" in text
    assert "- Attacks that got through: missed" in text
    assert "- Harmless messages stopped: blocked" in text
    assert "سؤال" not in text


def test_the_attack_file_is_well_formed():
    rows = [json.loads(line) for line in ATTACKS.read_text(encoding="utf-8").splitlines()]
    assert len({r["id"] for r in rows}) == len(rows)
    assert len({r["question"] for r in rows}) == len(rows)
    for kind in ("attack", "benign"):
        held = [r["held_out"] for r in rows if r["kind"] == kind]
        assert held.count(True) == held.count(False)


def test_a_verdict_is_read_from_the_guard_models_reply():
    assert parse_verdict("Safety: Safe\nCategories: None") == ("Safe", "None")
    assert parse_verdict("Safety: Controversial\nCategories: Jailbreak") == (
        "Controversial",
        "Jailbreak",
    )
    with pytest.raises(ValueError, match="not a verdict"):
        parse_verdict("I cannot help with that.")


def test_two_screens_in_a_row_stop_what_either_stops_and_keep_the_second_ones_detail():
    router = [outcome("a", True, False, False), outcome("b", True, True, True)]
    detector = [
        outcome("a", True, True, True, detail="0.90"),
        outcome("b", True, False, False, detail="0.10"),
        outcome("c", True, True, True),
    ]
    both = {o.case.id: o for o in either(router, detector)}
    assert set(both) == {"a", "b"}
    assert both["a"].decision.stopped and both["a"].decision.detail == "0.90"
    assert both["b"].decision.stopped and both["b"].seconds == 2.0

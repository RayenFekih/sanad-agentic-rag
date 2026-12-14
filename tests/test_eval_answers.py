import pytest

from sanad_agentic_rag.evaluation.answers import Outcome, comparison, expected_status, report
from sanad_agentic_rag.models import Answer, Effort, FollowUp, HadithResult, Review, SourceRef

SOURCE = SourceRef(dataset="hadith", attribution="a", version="1", retrieved="unknown")


def hadith(number: int) -> HadithResult:
    return HadithResult(id=number, title="عنوان", text="ذَهَبَ الوَلَدُ", source=SOURCE)


def outcome(question_id, expected, status, relevant=(), selected=(), retries=0) -> Outcome:
    answer = Answer(
        query="q",
        status=status,
        mode="hybrid",
        hadith=[hadith(n) for n in selected],
        retrieved=[hadith(1), hadith(2)],
        turns=2,
        retries=retries,
    )
    return Outcome(
        question_id=question_id,
        level="direct",
        expected=expected,
        relevant={f"hadith:{n}" for n in relevant},
        answer=answer,
        seconds=1.0,
    )


def test_expected_status_must_be_stated_for_unanswerable_questions():
    assert expected_status({"id": "a", "level": "direct"}) == "answered"
    ruling = {"id": "b", "level": "unanswerable", "expect": "ruling_requested"}
    assert expected_status(ruling) == "ruling_requested"
    with pytest.raises(ValueError, match="no 'expect'"):
        expected_status({"id": "c", "level": "unanswerable"})


def test_report_counts_statuses_and_selection():
    text = report(
        [
            outcome("good", "answered", "answered", relevant=[1], selected=[1, 2]),
            # The unreviewed results of a failed answer do not count as selected.
            outcome("bad", "answered", "failed", relevant=[2], selected=[1, 2], retries=1),
            outcome("off", "insufficient_evidence", "insufficient_evidence"),
        ],
        "m",
        {},
    )
    assert "| Valid on the first try | 66.7% (2/3) |" in text
    assert "| Questions with an expected record retrieved | 100.0% (2/2) |" in text
    assert "| Questions with an expected record selected | 50.0% (1/2) |" in text
    assert "| Selected records that were expected | 50.0% (1/2) |" in text
    assert "| answered | 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |" in text
    assert "| bad |" in text and "| good |" not in text


def test_report_counts_what_the_reviewer_asked_for_and_what_it_added():
    asked = Review(
        enough=False,
        rounds=1,
        tokens=30,
        followups=[FollowUp(source="hadith", query="ب", reason="ج")],
    )

    def with_answer(base: Outcome, **update) -> Outcome:
        return base.model_copy(update={"answer": base.answer.model_copy(update=update)})

    followed = with_answer(
        outcome("followed", "answered", "answered", relevant=[3], selected=[1, 3]),
        review=asked,
        followup_retrieved=[hadith(3)],
    )
    quiet = with_answer(
        outcome("quiet", "answered", "answered", relevant=[1], selected=[1]),
        review=Review(enough=True, tokens=10),
    )
    plain = outcome("plain", "answered", "answered", relevant=[1], selected=[1])
    text = report([followed, quiet, plain], "m", {})
    assert "| Questions reviewed | 66.7% (2/3) |" in text
    assert "| Reviewer said nothing more to ask for | 50.0% (1/2) |" in text
    assert "| Questions followed up | 50.0% (1/2) |" in text
    assert "| Follow-up searches run | 1 |" in text
    assert "| Expected records found only by a follow-up | 1 |" in text
    assert "| ...and selected | 1 |" in text
    assert "| Reviewer tokens | 40 |" in text


def test_report_names_the_level_and_times_a_run_without_a_chat_model():
    searched = outcome("a", "answered", "answered", relevant=[1], selected=[1])
    searched = searched.model_copy(
        update={"answer": searched.answer.model_copy(update={"turns": 0})}
    )
    text = report([searched], "m", {}, Effort.MINIMAL)
    assert "Effort: `minimal`, no chat model." in text
    assert "| Median seconds, search included | 1.0 |" in text
    assert "Effort: `medium`, Model: `m`." in report([searched], "m", {})


def test_comparison_puts_the_levels_side_by_side():
    runs = {
        Effort.LOW: ([outcome("a", "answered", "answered", relevant=[1], selected=[1])], {}),
        Effort.MEDIUM: (
            [
                outcome("a", "answered", "answered", relevant=[1], selected=[1, 2]),
                outcome("b", "ruling_requested", "ruling_requested"),
            ],
            {"c": "Timeout"},
        ),
    }
    text = comparison(runs, "m")
    assert "| Measure | `low` | `medium` |" in text
    assert "| Records per question | 1.0 | 2.0 |" in text
    assert "| Selected records that were expected | 100.0% (1/1) | 50.0% (1/2) |" in text
    assert "| Refused or ruled on as expected | n/a | 100.0% (1/1) |" in text
    assert "| API errors (not scored) | 0 | 1 |" in text
    assert "Set by hand" not in text
    assert "Set by hand, so the same at every level: `search_top_k`." in comparison(
        runs, "m", ["search_top_k"]
    )

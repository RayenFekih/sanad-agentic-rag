import pytest

from sanad_agentic_rag.evaluation.answers import Outcome, expected_status, report
from sanad_agentic_rag.models import Answer, HadithResult, SourceRef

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

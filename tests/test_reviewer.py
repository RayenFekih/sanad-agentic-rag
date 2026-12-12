"""The reviewer, with a fake model and a fake searcher: no services, no API calls."""

import json

import httpx
import pytest
from openai import APIConnectionError

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.model import Reply
from sanad_agentic_rag.graph.research import Findings, combine
from sanad_agentic_rag.graph.review import review, worth_reviewing
from sanad_agentic_rag.graph.validate import check_review
from sanad_agentic_rag.models import (
    AnswerStatus,
    AyahText,
    HadithResult,
    QuranResult,
    SourceRef,
    SourceType,
)

SOURCE = SourceRef(dataset="hadith", attribution="a", version="1", retrieved="unknown")
BOTH = [SourceType.QURAN, SourceType.HADITH]
TRIED = {SourceType.QURAN: ["سؤال", "ذهب الولد"], SourceType.HADITH: ["سؤال"]}


def passage(aya: int) -> QuranResult:
    ayah = AyahText(sura=2, aya=aya, uthmani="نص العرض")
    return QuranResult(ayat=[ayah], tafsir_name="t", tafsir="شرح", sources=[SOURCE])


def hadith(number: int, grade: str | None = None) -> HadithResult:
    return HadithResult(id=number, title="عنوان", text="نص الحديث", grade=grade, source=SOURCE)


class FakeSearcher:
    def model_text(self, result):
        return f"نص {result.id}" if isinstance(result, HadithResult) else "نص المقطع"


def found(source, status, selected, retrieved=None) -> Findings:
    return Findings(
        source=source, status=status, selected=selected, retrieved=retrieved or selected
    )


QURAN = found(SourceType.QURAN, AnswerStatus.ANSWERED, [passage(1)], [passage(1), passage(2)])
HADITH = found(SourceType.HADITH, AnswerStatus.INSUFFICIENT, [], [hadith(7)])


def reply(enough=False, followups=()) -> str:
    return json.dumps({"enough": enough, "followups": list(followups)}, ensure_ascii=False)


def want(source="hadith", query="قرأ الطالب", reason="يشرح الآية") -> dict:
    return {"source": source, "query": query, "reason": reason}


# check_review


def test_enough_means_no_follow_up_even_if_some_are_listed():
    assert check_review(reply(True, [want()]), BOTH, TRIED, 2) == []


def test_each_follow_up_is_kept_as_asked_and_trimmed():
    kept = check_review(reply(followups=[want(query=" قرأ الطالب ")]), BOTH, TRIED, 2)
    assert [(f.source, f.query, f.reason) for f in kept] == [
        (SourceType.HADITH, "قرأ الطالب", "يشرح الآية")
    ]


def test_a_query_already_searched_is_dropped_whatever_its_diacritics():
    asked = [want("quran", "ذَهَبَ  الولد"), want("hadith", "سُؤال"), want("hadith", "جديد")]
    kept = check_review(reply(followups=asked), BOTH, TRIED, 5)
    assert [f.query for f in kept] == ["جديد"]


def test_the_same_query_twice_in_one_reply_is_kept_once():
    kept = check_review(reply(followups=[want(), want()]), BOTH, TRIED, 5)
    assert len(kept) == 1


def test_the_same_query_for_the_other_source_is_a_different_search():
    asked = [want("quran", "قرأ الطالب"), want("hadith", "قرأ الطالب")]
    assert len(check_review(reply(followups=asked), BOTH, TRIED, 5)) == 2


@pytest.mark.parametrize(
    "bad",
    [want(query="  "), want(reason=" "), want(source="quran")],
)
def test_a_follow_up_without_a_query_or_reason_or_for_a_disallowed_source_is_dropped(bad):
    assert check_review(reply(followups=[bad]), [SourceType.HADITH], TRIED, 2) == []


def test_only_the_first_follow_ups_up_to_the_limit_are_kept():
    asked = [want(query=f"استعلام {n}") for n in "أبت"]
    assert [f.query for f in check_review(reply(followups=asked), BOTH, TRIED, 2)] == [
        "استعلام أ",
        "استعلام ب",
    ]


@pytest.mark.parametrize(
    "bad", ["", "not json", json.dumps({"enough": "yes"}), json.dumps({"enough": False})]
)
def test_a_reply_that_is_not_a_review_is_an_error(bad):
    with pytest.raises(ValueError):
        check_review(bad, BOTH, TRIED, 2)


# worth_reviewing


@pytest.mark.parametrize(
    ("statuses", "worth"),
    [
        ([AnswerStatus.ANSWERED, AnswerStatus.INSUFFICIENT], True),
        ([AnswerStatus.INSUFFICIENT, AnswerStatus.INSUFFICIENT], True),
        ([AnswerStatus.ANSWERED, AnswerStatus.FAILED], True),
        ([AnswerStatus.ANSWERED, AnswerStatus.RULING], False),
        ([AnswerStatus.FAILED, AnswerStatus.FAILED], False),
        ([], False),
    ],
)
def test_nothing_is_reviewed_after_a_ruling_or_when_everything_failed(statuses, worth):
    findings = [found(SourceType.QURAN, status, []) for status in statuses]
    assert worth_reviewing(findings) is worth


# review


def run(*replies, settings=None, findings=None, allowed=BOTH):
    sent: list[tuple[str, list[dict], dict]] = []

    def chat(model, messages, response_format):
        sent.append((model, messages, response_format))
        outcome = replies[len(sent) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    settings = settings or Settings(_env_file=None)
    result = review(
        chat,
        FakeSearcher(),
        settings,
        " سؤال ",
        [QURAN, HADITH] if findings is None else findings,
        TRIED,
        allowed,
    )
    return result, sent


def test_the_reviewer_reads_both_selections_and_what_was_left_out():
    result, sent = run(Reply(content=reply(True), prompt_tokens=7, completion_tokens=3))
    user = sent[0][1][1]["content"]
    assert user.startswith("السؤال:\nسؤال\n")
    assert "[A1] نص المقطع" in user  # selected, in full
    assert "[A2] نص المقطع" in user  # not selected, one line
    assert user.index("المختار:\n[A1]") < user.index("غير المختار:\n[A2]")
    assert prompts.NOTHING_SELECTED in user  # the hadith researcher selected nothing
    assert "[H1] نص 7" in user
    assert "quran: سؤال | ذهب الولد" in user
    assert (result.followups, result.failed) == ([], False)
    assert (result.prompt_tokens, result.completion_tokens) == (7, 3)


def test_a_selected_hadith_is_shown_with_its_grade_as_stored():
    graded = found(SourceType.HADITH, AnswerStatus.ANSWERED, [hadith(9, "صحيح")])
    ungraded = found(SourceType.QURAN, AnswerStatus.ANSWERED, [hadith(8)])
    _, sent = run(Reply(content=reply(True)), findings=[graded, ungraded])
    user = sent[0][1][1]["content"]
    assert prompts.EVIDENCE_GRADE.format(grade="صحيح") in user
    assert user.count("الدرجة") == 1  # a missing grade is not filled in


def test_follow_ups_come_back_checked():
    result, _ = run(Reply(content=reply(followups=[want(), want("quran", "ذهب الولد")])))
    assert [(f.source, f.query) for f in result.followups] == [(SourceType.HADITH, "قرأ الطالب")]


def test_the_review_model_is_used_when_set_and_the_chat_model_when_not():
    _, sent = run(Reply(content=reply(True)), settings=Settings(_env_file=None, chat_model="c"))
    assert sent[0][0] == "c"
    settings = Settings(_env_file=None, chat_model="c", review_model="r")
    _, sent = run(Reply(content=reply(True)), settings=settings)
    assert sent[0][0] == "r"


def test_the_limit_is_in_the_prompt_and_the_schema_is_strict():
    settings = Settings(_env_file=None, review_max_followups=3)
    _, sent = run(Reply(content=reply(True)), settings=settings)
    assert "ولا تزد على 3" in sent[0][1][0]["content"]
    assert sent[0][2]["json_schema"]["strict"] is True


def test_a_bad_reply_is_asked_for_once_more_and_both_calls_are_counted():
    result, sent = run(
        Reply(content="oops", prompt_tokens=5, completion_tokens=1),
        Reply(content=reply(followups=[want()]), prompt_tokens=6, completion_tokens=2),
    )
    assert len(sent) == 2
    assert (len(result.followups), result.failed) == (1, False)
    assert (result.prompt_tokens, result.completion_tokens) == (11, 3)


def test_two_bad_replies_fail_the_review_without_raising():
    result, sent = run(Reply(content="", prompt_tokens=5), Reply(content="{}", prompt_tokens=5))
    assert len(sent) == 2
    assert (result.followups, result.failed, result.prompt_tokens) == ([], True, 10)


def test_an_api_error_fails_the_review_without_raising():
    error = APIConnectionError(request=httpx.Request("POST", "http://x"))
    for outcome in (error, httpx.ConnectError("down")):
        result, sent = run(outcome)
        assert (result.followups, result.failed, len(sent)) == ([], True, 1)


def test_no_model_is_called_when_there_is_nothing_to_review():
    ruled = found(SourceType.QURAN, AnswerStatus.RULING, [])
    assert run(findings=[ruled, HADITH])[0] is None


# combine


def test_rounds_of_one_source_become_one_without_repeats():
    first = found(SourceType.HADITH, AnswerStatus.INSUFFICIENT, [], [hadith(1), hadith(2)])
    later = found(SourceType.HADITH, AnswerStatus.ANSWERED, [hadith(2)], [hadith(2), hadith(3)])
    later = later.model_copy(update={"round": 1})
    [one] = combine([later, first, QURAN])[1:]
    assert one.status is AnswerStatus.ANSWERED
    assert [r.id for r in one.selected] == [2]
    assert [r.id for r in one.retrieved] == [1, 2, 3]


def test_the_sources_come_in_a_fixed_order_and_a_failed_round_changes_nothing():
    failed = found(SourceType.QURAN, AnswerStatus.FAILED, []).model_copy(update={"round": 1})
    both = combine([HADITH, failed, QURAN])
    assert [f.source for f in both] == [SourceType.QURAN, SourceType.HADITH]
    assert both[0].status is AnswerStatus.ANSWERED and both[0].selected == QURAN.selected


def test_a_better_graded_narration_from_a_follow_up_stands_for_a_weaker_one():
    weak = HadithResult(id=1, title="ع", text="ذهب الولد إلى المدرسة", grade="حسن", source=SOURCE)
    strong = weak.model_copy(update={"id": 2, "grade": "صحيح"})
    first = found(SourceType.HADITH, AnswerStatus.ANSWERED, [weak])
    later = found(SourceType.HADITH, AnswerStatus.ANSWERED, [strong]).model_copy(
        update={"round": 1}
    )
    [one] = combine([first, later])
    assert one.selected == [strong]

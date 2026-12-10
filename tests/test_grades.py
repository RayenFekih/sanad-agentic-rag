"""Grade words with ordinary sentences: no source text."""

import pytest

from sanad_agentic_rag.graph.grades import GradeGroup, grade_group, prefer_authentic, same_matn
from sanad_agentic_rag.models import HadithResult, SourceRef

SOURCE = SourceRef(dataset="hadith", attribution="a", version="1", retrieved="unknown")
SENTENCE = "ذهب الولد إلى المدرسة في الصباح الباكر"


def record(number: int, grade: str | None, quoted: str, narrator: str = "قال سالم") -> HadithResult:
    return HadithResult(
        id=number, title="عنوان", text=f"{narrator}: «{quoted}»", grade=grade, source=SOURCE
    )


@pytest.mark.parametrize(
    ("grade", "group"),
    [
        ("صحيح", GradeGroup.SAHIH),
        ("صَحِيحٌ لغيره", GradeGroup.SAHIH),
        ("إسناده صحيح", GradeGroup.SAHIH),
        ("حسن صحيح", GradeGroup.SAHIH),
        ("صححه فلان", GradeGroup.SAHIH),
        ("صحيح دون الجملة الأخيرة", GradeGroup.SAHIH),
        ("حسن", GradeGroup.HASAN),
        ("إسناده حسن", GradeGroup.HASAN),
        ("الأول صحيح والثاني حسن", GradeGroup.HASAN),
        ("رجاله رجال الصحيح", GradeGroup.OTHER),
        ("", GradeGroup.OTHER),
        (None, GradeGroup.OTHER),
        ("ضعيف", GradeGroup.WEAK),
        ("الأول ضعيف، والثاني صحيح", GradeGroup.WEAK),
        ("لا يصح", GradeGroup.WEAK),
    ],
)
def test_grade_groups(grade, group):
    assert grade_group(grade) is group


def test_the_same_quoted_words_from_another_narrator_are_one_narration():
    assert same_matn(record(1, None, SENTENCE), record(2, None, SENTENCE, "وعن خالد"))


@pytest.mark.parametrize(
    "other",
    [
        "ذهب الولد إلى المكتبة في المساء المتأخر",
        # Similar wording, with one word that changes what is said.
        "ذهب الولد إلى المدرسة في المساء الباكر",
    ],
)
def test_similar_wording_with_other_content_stays_separate(other):
    assert not same_matn(record(1, None, SENTENCE), record(2, None, other))


def test_short_quotes_need_the_whole_text_to_match():
    assert not same_matn(record(1, None, "ذهب الولد"), record(2, None, "ذهب الولد", "وعن خالد"))
    assert same_matn(record(1, None, "ذهب الولد"), record(2, None, "ذهب الولد"))


def test_better_graded_records_come_first_and_relevance_order_holds_within_a_group():
    hasan = record(1, "حسن", "قرأ الطالب كتابه ثم نام")
    first = record(2, "صحيح", "فتح التاجر دكانه قبل الظهر")
    second = record(3, "صحيح", SENTENCE)
    assert prefer_authentic([hasan, first, second], [hasan, first, second]) == [
        first,
        second,
        hasan,
    ]


def test_a_better_graded_twin_takes_the_place_of_the_selected_record():
    weaker = record(1, "حسن", SENTENCE)
    better = record(2, "صحيح", SENTENCE, "وعن خالد")
    assert prefer_authentic([weaker], [weaker, better]) == [better]
    assert prefer_authentic([weaker, better], [weaker, better]) == [better]


def test_on_equal_grades_the_first_selected_record_stays():
    one = record(1, "صحيح", SENTENCE)
    two = record(2, "صحيح", SENTENCE, "وعن خالد")
    assert prefer_authentic([two, one], [one, two]) == [two]


def test_the_records_themselves_are_not_changed():
    graded = record(1, "صَحِيحٌ", SENTENCE)
    assert prefer_authentic([graded], [graded])[0] is graded

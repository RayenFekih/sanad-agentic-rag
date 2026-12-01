import pytest

from sanad_agentic_rag.normalize import BASMALA, ayah_matching_copy, matching_copy


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("كَتَبَ الطَّالِبُ دَرْسًا", "كتب الطالب درسا"),
        ("كتـــاب", "كتاب"),
        ("أ إ آ ٱ", "ا ا ا ا"),
        ("على مستشفى", "علي مستشفي"),
        # Kept: ta marbuta and hamza carriers.
        ("مدرسة سؤال رئيس سماء", "مدرسة سؤال رئيس سماء"),
        # A hamza typed as a combining mark stays on its carrier.
        ("سو\u0654ال", "سؤال"),
    ],
)
def test_matching_copy(text, expected):
    assert matching_copy(text) == expected


def test_basmala_is_left_out_of_a_first_ayah():
    assert ayah_matching_copy(2, 1, f"{BASMALA} الجَوُّ") == "الجو"


@pytest.mark.parametrize(("sura", "aya"), [(1, 1), (9, 1), (2, 2)])
def test_other_ayat_keep_everything(sura, aya):
    assert ayah_matching_copy(sura, aya, BASMALA) == matching_copy(BASMALA)


def test_missing_basmala_is_an_error():
    with pytest.raises(ValueError, match="basmala"):
        ayah_matching_copy(2, 1, "الجَوُّ")

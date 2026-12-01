import pytest

from sanad_agentic_rag.normalize import (
    BASMALA,
    ayah_matching_copy,
    embedding_copy,
    matching_copy,
)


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


def code(*points: int) -> str:
    return "".join(map(chr, points))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # A pause mark leaves no double space; newlines, tabs and no-break spaces collapse.
        (f"ذهب {code(0x06DA)} الولد", "ذهب الولد"),
        (f"  ذهب\n\tالولد{code(0xA0)}الصغير ", "ذهب الولد الصغير"),
        # Zero-width, direction and private-use characters are deleted.
        (f"{code(0x200C)}ذهب{code(0x200F)} الولد{code(0xF020)}", "ذهب الولد"),
        # A prefix joined to a quoted word by tatweel is rejoined.
        ("وصلنا بـ«تونس» أمس", "وصلنا بتونس أمس"),
        ('وصلنا بـ "تونس" أمس', "وصلنا بتونس أمس"),
        ("قال «تونس»", "قال «تونس»"),
        # Persian letters and Arabic-Indic digits are unified.
        (f"{code(0x06A9)}تاب {code(0x0661, 0x0662)}", "كتاب 12"),
        # Letters and punctuation stay.
        ("أين ذهبَ إلى؟", "أين ذهب إلى؟"),
    ],
)
def test_embedding_copy(text, expected):
    assert embedding_copy(text) == expected


def test_salutation_character_is_written_out():
    assert embedding_copy(f"الرجل{code(0xFDFA)} قال").split() == [
        "الرجل",
        "صلى",
        "الله",
        "عليه",
        "وسلم",
        "قال",
    ]


def test_basmala_is_left_out_of_a_first_ayah():
    assert ayah_matching_copy(2, 1, f"{BASMALA} الجَوُّ") == "الجو"


@pytest.mark.parametrize(("sura", "aya"), [(1, 1), (9, 1), (2, 2)])
def test_other_ayat_keep_everything(sura, aya):
    assert ayah_matching_copy(sura, aya, BASMALA) == matching_copy(BASMALA)


def test_missing_basmala_is_an_error():
    with pytest.raises(ValueError, match="basmala"):
        ayah_matching_copy(2, 1, "الجَوُّ")

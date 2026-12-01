from pathlib import Path

import pytest
from conftest import KEYS, TEXTS, hadith_row

from sanad_agentic_rag.cli import main
from sanad_agentic_rag.models import Dataset
from sanad_agentic_rag.store import Store


@pytest.fixture
def db(tmp_path: Path) -> Path:
    return tmp_path / "store.db"


def run(db: Path, dataset: str, file: Path, *extra: str) -> int:
    args = ["ingest", dataset, "--file", str(file), "--db", str(db)]
    args += ["--retrieved", "2026-01-31"]
    if dataset != "quran-simple":
        args += ["--version", "unknown"]
    return main(args + list(extra))


def test_quran_texts_are_stored_exactly(db, uthmani_file, muyassar_file):
    assert run(db, "quran-uthmani", uthmani_file()) == 0
    assert run(db, "tafsir-muyassar", muyassar_file()) == 0
    with Store(db) as store:
        assert [a.uthmani.encode() for a in store.iter_ayat()] == [t.encode() for t in TEXTS]
        assert [t.text.encode() for t in store.iter_tafsir()] == [t.encode() for t in TEXTS]
        assert store.get_tafsir(1, 1).footnotes == ""


def test_ayah_joins_both_spellings(db, uthmani_file, tanzil_file):
    assert run(db, "quran-uthmani", uthmani_file()) == 0
    assert run(db, "quran-simple", tanzil_file()) == 0
    with Store(db) as store:
        ayah = store.get_ayah(2, 1)
        assert ayah.uthmani == TEXTS[1]
        assert ayah.simple.startswith("بِسمِ")
        assert ayah.matching_text == "قرات اختي"
        stamp = store.get_stamp(Dataset.QURAN_SIMPLE)
        assert stamp.version == "9.9"
        assert "Test notice" in stamp.notice
        assert store.get_ayah(3, 1) is None


def test_hadith_round_trip(db, hadith_file):
    assert run(db, "hadith", hadith_file()) == 0
    with Store(db) as store:
        hadith = store.get_hadith(1)
        assert hadith.text.encode() == TEXTS[0].encode()
        assert hadith.hints == ["فائدة أولى", "فائدة ثانية"]
        assert hadith.words_meanings[0].word == "المدرسة"
        assert hadith.category_ids == [7]
        assert (hadith.version, hadith.current) == (2, 1)
        assert store.get_category(7).title == "تصنيف"


def test_missing_values_stay_missing_and_are_reported(db, hadith_file, capsys):
    row = hadith_row(1, grade=None, hints=None, words_meanings=None, reference="")
    assert run(db, "hadith", hadith_file([row])) == 0
    out = capsys.readouterr().out
    assert "1 hadith without grade" in out
    assert "1 hadith without reference" in out
    with Store(db) as store:
        hadith = store.get_hadith(1)
        assert (hadith.grade, hadith.hints, hadith.words_meanings) == (None, None, None)
        assert hadith.reference == ""


def test_blank_word_meanings_are_kept_and_reported(db, hadith_file, capsys):
    raw = '[{"word": "كلمة", "meaning": null}, {"word": "أخرى", "meaning": ""}]'
    assert run(db, "hadith", hadith_file([hadith_row(1, words_meanings=raw)])) == 0
    assert "blank word meaning: 1" in capsys.readouterr().out
    with Store(db) as store:
        hadith = store.get_hadith(1)
        assert [w.meaning for w in hadith.words_meanings] == [None, ""]
        assert hadith.words_meanings_raw == raw


@pytest.mark.parametrize(
    "changes",
    [{"hints": "[not json"}, {"words_meanings": '[{"word": "x"}]'}, {"hadeeth": ""}],
)
def test_bad_hadith_keeps_the_old_data(db, hadith_file, changes, capsys):
    assert run(db, "hadith", hadith_file()) == 0
    assert run(db, "hadith", hadith_file([hadith_row(1, **changes)])) == 1
    assert "hadith 1" in capsys.readouterr().err
    with Store(db) as store:
        assert store.get_hadith(1).text == TEXTS[0]


def test_duplicate_hadith_ids_are_rejected(db, hadith_file, capsys):
    assert run(db, "hadith", hadith_file([hadith_row(1), hadith_row(1)])) == 1
    assert "duplicate hadith ids" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("keys", "texts", "message"),
    [
        (KEYS[:2], TEXTS[:2], "expected 3 ayat"),
        ([KEYS[0], KEYS[1], KEYS[1]], TEXTS, "duplicate sura:aya"),
        ([(2, 1), (2, 2), (2, 3)], TEXTS, "expected 2 suras"),
        (KEYS, [TEXTS[0], "", TEXTS[2]], "at least 1 character"),
    ],
)
def test_failed_reingest_keeps_the_old_data(db, uthmani_file, keys, texts, message, capsys):
    assert run(db, "quran-uthmani", uthmani_file()) == 0
    assert run(db, "quran-uthmani", uthmani_file(keys, texts)) == 1
    assert message in capsys.readouterr().err
    with Store(db) as store:
        assert [a.uthmani for a in store.iter_ayat()] == TEXTS


def test_quran_datasets_must_share_keys(db, uthmani_file, muyassar_file, capsys):
    assert run(db, "quran-uthmani", uthmani_file()) == 0
    assert run(db, "tafsir-muyassar", muyassar_file([(1, 1), (2, 1), (2, 3)])) == 1
    assert "keys differ from stored quran-uthmani" in capsys.readouterr().err


def test_unreadable_tanzil_row_is_rejected(db, tanzil_file, capsys):
    path = tanzil_file(["a", f"{'x'}'y", "c"])
    assert run(db, "quran-simple", path) == 1
    assert "unreadable row" in capsys.readouterr().err


def test_version_must_agree_with_the_tanzil_file(db, tanzil_file, capsys):
    assert run(db, "quran-simple", tanzil_file(), "--version", "1.0") == 1
    assert "the file says 9.9" in capsys.readouterr().err


def test_database_path_setting(tmp_path, monkeypatch, uthmani_file):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SANAD_DATABASE_PATH", raising=False)
    file = str(uthmani_file())
    args = ["ingest", "quran-uthmani", "--file", file, "--version", "1", "--retrieved", "unknown"]

    env_lines = ["SANAD_DATABASE_PATH=from_file.db", "OTHER=1"]
    (tmp_path / ".env").write_text("\n".join(env_lines), encoding="utf-8")
    assert main(args) == 0
    assert (tmp_path / "from_file.db").exists()

    monkeypatch.setenv("SANAD_DATABASE_PATH", "from_env.db")
    assert main(args) == 0
    assert (tmp_path / "from_env.db").exists()

    assert main([*args, "--db", "from_option.db"]) == 0
    assert (tmp_path / "from_option.db").exists()


def test_retrieval_date_is_checked(db, uthmani_file):
    assert run(db, "quran-uthmani", uthmani_file(), "--retrieved", "yesterday") == 1
    assert not db.exists()

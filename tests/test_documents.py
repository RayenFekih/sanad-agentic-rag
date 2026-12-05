from pathlib import Path

from sanad_agentic_rag.cli import main
from sanad_agentic_rag.models import Hadith
from sanad_agentic_rag.search.documents import Document, hadith_parts, quran_documents
from sanad_agentic_rag.search.embed import estimate
from sanad_agentic_rag.store import Store


def words(text: str) -> int:
    return len(text.split())


def hadith(text: str, explanation: str | None = None) -> Hadith:
    return Hadith(
        id=1, title="عنوان", text=text, explanation=explanation, tarteeb=1, version=1, current=1
    )


def test_short_record_is_one_part():
    assert hadith_parts(hadith("ذَهَبَ الولد", "إلى المدرسة"), words, 10) == [
        "عنوان ذهب الولد إلى المدرسة"
    ]


def test_long_record_is_cut_at_lines_then_sentences_then_words():
    record = hadith("واحد اثنان\nثلاثة أربعة. خمسة ستة.", "سبعة ثمانية تسعة عشرة")
    assert hadith_parts(record, words, 3) == [
        "عنوان واحد اثنان",
        "عنوان ثلاثة أربعة.",
        "عنوان خمسة ستة.",
        "عنوان سبعة ثمانية",
        "عنوان تسعة عشرة",
    ]


def test_shared_passage_is_one_document(tmp_path: Path, tanzil_file, muyassar_file):
    db = tmp_path / "store.db"
    common = ["--db", str(db), "--retrieved", "unknown"]
    passages = ["شرح أول", "شرح أول", "شرح ثان"]
    muyassar = muyassar_file(texts=passages)
    assert (
        main(["ingest", "tafsir-muyassar", "--file", str(muyassar), "--version", "1", *common]) == 0
    )
    assert main(["ingest", "quran-simple", "--file", str(tanzil_file()), *common]) == 0
    with Store(db) as store:
        plain = list(quran_documents(store, with_ayat=False))
        joined = list(quran_documents(store, with_ayat=True))

    assert [d.record_ids for d in plain] == [["quran:1:1", "quran:2:1"], ["quran:2:2"]]
    assert plain[0].text == "شرح أول"
    # The ayat come first, without the basmala that opens 2:1.
    assert joined[0].text == "ذهب الولد قرأت أختي شرح أول"


def test_identical_texts_are_counted_once():
    documents = [Document(id=str(n), record_ids=[], text="نص واحد") for n in range(2)]
    result = estimate(documents, words)
    assert (result.documents, result.tokens, result.longest) == (1, 2, 2)

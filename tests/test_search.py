"""Reference and phrase lookups need no services. Hybrid needs SANAD_TEST_OPENSEARCH_URL."""

import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from sanad_agentic_rag.cli import main
from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.normalize import BASMALA
from sanad_agentic_rag.search.documents import hadith_documents, quran_documents
from sanad_agentic_rag.search.embed import VectorCache
from sanad_agentic_rag.search.index import build_index, connect, hadith_metadata
from sanad_agentic_rag.search.query import Searcher
from sanad_agentic_rag.store import Store

URL = os.environ.get("SANAD_TEST_OPENSEARCH_URL")
NAME = "sanad-test-search"
# Same keys as the other fixtures: 1:1, 2:1, 2:2. Only 2:1 carries a basmala.
SIMPLE = ["ذَهَبَ الوَلَدُ", f"{BASMALA} قَرَأَتْ أُخْتِي", "الجَوُّ جَمِيلٌ"]
UTHMANI = ["نص العرض الأول", "نص العرض الثاني", "نص العرض الثالث"]


@pytest.fixture
def db(tmp_path: Path, uthmani_file, tanzil_file, muyassar_file, hadith_file) -> Path:
    path = tmp_path / "store.db"
    common = ["--db", str(path), "--retrieved", "unknown"]
    for dataset, file, version in [
        ("quran-uthmani", uthmani_file(texts=UTHMANI), ["--version", "1"]),
        ("quran-simple", tanzil_file(texts=SIMPLE), []),
        (
            "tafsir-muyassar",
            muyassar_file(texts=["شرح أول", "شرح ثان", "شرح ثالث"]),
            ["--version", "1"],
        ),
        ("hadith", hadith_file(), ["--version", "1"]),
    ]:
        assert main(["ingest", dataset, "--file", str(file), *version, *common]) == 0
    return path


def searcher(db: Path, **kwargs) -> Searcher:
    return Searcher(Settings(database_path=db, search_model="m", _env_file=None), **kwargs)


def refs(results) -> list[str]:
    return [ref for result in results.ayat for ref in result.matched]


def test_reference_is_looked_up_directly(db):
    with searcher(db) as s:
        found = s.search("2:2")
        assert found.mode == "reference"
        assert refs(found) == ["2:2"]
        assert found.ayat[0].ayat[0].uthmani == UTHMANI[2]
        assert found.ayat[0].sources[0].attribution == "Source: QuranEnc.com"
        with pytest.raises(ValueError, match="no such ayah"):
            s.search("9:9")


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("قرأت اختي", ["2:1"]),
        ("أختي، الجو", ["2:1", "2:2"]),
        ("بسم الله الرحمن الرحيم قرأت", ["2:1"]),
    ],
)
def test_quoted_phrase_is_matched_across_ayat_and_after_a_basmala(db, phrase, expected):
    with searcher(db) as s:
        found = s.search(f"«{phrase}»")
    assert (found.mode, found.exact_match, refs(found)) == ("phrase", True, expected)


def test_phrase_in_hadith_respects_filters(db):
    with searcher(db) as s:
        assert [h.id for h in s.search('"الولد الى المدرسة"').hadith] == [1]
        found = s.search('"الولد الى المدرسة"', categories=[7], grades=["درجة تجريبية"])
        assert found.total_hadith == 1
        assert found.hadith[0].source.attribution == "Source: HadeethEnc.com"


def test_what_the_researchers_tools_read_from_the_store(db):
    with searcher(db) as s:
        passage = s.search("2:1").ayat[0]
        assert [r.ayat[0].aya for r in s.neighbours(passage)] == [2]
        assert s.subcategories() == [(7, "تصنيف")]
        assert s.subcategories(7) == []
        assert s.category_within(7, [7]) and not s.category_within(7, [8])
        assert s.hadith_notes(1) == "المدرسة : مكان التعلم فائدة أولى فائدة ثانية"


def test_the_store_and_the_vector_cache_work_from_other_threads(db, tmp_path):
    # The researchers run on their own threads and share one searcher.
    with VectorCache(tmp_path / "cache.db") as cache, searcher(db) as s:

        def use(number: int) -> tuple:
            cache.put("e", "m", [str(number)], [[float(number)]])
            return cache.get("e", "m", str(number)), s.search("2:2").mode

        with ThreadPoolExecutor(2) as pool:
            assert list(pool.map(use, [1, 2])) == [([1.0], "reference"), ([2.0], "reference")]


@pytest.mark.skipif(not URL, reason="needs OpenSearch")
def test_hybrid_returns_stored_text_and_a_missed_phrase_says_so(db, tmp_path):
    client = connect(URL)
    with Store(db) as store:
        documents = [*quran_documents(store, with_ayat=True), *hadith_documents(store, len)]
        metadata = hadith_metadata(store)
    try:
        with VectorCache(tmp_path / "cache.db") as cache:
            cache.put("e", "m", [d.text for d in documents], [[1.0, 0.5]] * len(documents))
            build_index(client, NAME, documents, metadata, "e", ["m"], cache)

        def send(model, texts):
            return [[1.0, 0.5]], 0

        with searcher(db, client=client, send=send, index=NAME) as s:
            found = s.search("الولد", top_k=2)
            assert (found.mode, found.exact_match) == ("hybrid", None)
            assert len(found.ayat) == 2
            assert found.ayat[0].ayat[0].uthmani in UTHMANI
            assert [h.id for h in found.hadith] == [1]

            missed = s.search("«كلمات غير موجودة»", sources=["hadith"], grades=["أخرى"])
            assert (missed.mode, missed.exact_match) == ("hybrid", False)
            assert missed.ayat == missed.hadith == []
    finally:
        client.indices.delete(index=NAME, params={"ignore_unavailable": "true"})


def test_the_store_closes_the_connections_of_threads_that_have_ended(tmp_path):
    with Store(tmp_path / "s.db") as store:
        for _ in range(20):
            worker = threading.Thread(target=lambda: store.get_hadith(1))
            worker.start()
            worker.join()
        # The main thread's, and the last worker's until another one opens.
        assert len(store._connections) == 2

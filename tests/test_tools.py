"""The researchers' tools, with a fake searcher and fake detectors."""

import json

import pytest

from sanad_agentic_rag.graph import detectors, prompts
from sanad_agentic_rag.graph.tools import Toolbox
from sanad_agentic_rag.models import (
    AyahText,
    HadithResult,
    QuranResult,
    SearchMode,
    SearchResults,
    SourceRef,
    SourceType,
)

SOURCE = SourceRef(dataset="hadith", attribution="a", version="1", retrieved="unknown")
SENTENCE = "ذهب الولد إلى المدرسة في الصباح الباكر"


def passage(aya: int) -> QuranResult:
    ayah = AyahText(sura=2, aya=aya, uthmani="نص العرض")
    return QuranResult(ayat=[ayah], tafsir_name="t", tafsir="شرح", sources=[SOURCE])


def hadith(number: int, text: str) -> HadithResult:
    return HadithResult(id=number, title="عنوان", text=text, source=SOURCE)


HELD = hadith(1, f"قال سالم: «{SENTENCE}»")
OTHER = hadith(2, "قرأ الطالب كتابه ثم نام")


class FakeSearcher:
    def __init__(self, phrase=()):
        self.phrase = list(phrase)
        self.searched: list[tuple[str, dict]] = []

    def search(self, query, sources, **filters):
        self.searched.append((query, filters))
        if ":" in query:
            return self._found(ayat=[passage(int(query.split(":")[1]))])
        return self._found(hadith=[HELD, OTHER])

    def lookup(self, query, sources, **filters):
        return self._found(hadith=self.phrase) if self.phrase else None

    def _found(self, ayat=(), hadith=()):
        return SearchResults(
            query="q", mode=SearchMode.HYBRID, ayat=list(ayat), hadith=list(hadith)
        )

    def neighbours(self, result):
        return [passage(result.ayat[0].aya - 1), passage(result.ayat[0].aya + 1)]

    def subcategories(self, parent):
        return [(7, "تصنيف")] if parent == 0 else []

    def category_within(self, category, allowed):
        return category in allowed

    def model_text(self, result):
        return "نص"


def box(source=SourceType.HADITH, searcher=None, **filters) -> Toolbox:
    return Toolbox(searcher or FakeSearcher(), source, filters)


def run(toolbox: Toolbox, tool: str, **arguments) -> str:
    return toolbox.run(tool, json.dumps(arguments, ensure_ascii=False))


def names(toolbox: Toolbox) -> list[str]:
    return [t["function"]["name"] for t in toolbox.definitions()]


def test_each_researcher_has_its_own_tools(monkeypatch):
    monkeypatch.setattr(detectors, "has_quran_detector", lambda: True)
    assert names(box(SourceType.QURAN)) == [
        "search_ayat",
        "find_phrase",
        "get_ayah",
        "get_context",
        "identify_quote",
        "submit",
    ]
    assert names(box()) == [
        "search_hadith",
        "find_phrase",
        "get_hadith",
        "browse_categories",
        "search_category",
        "identify_quote",
        "submit",
    ]


def test_without_the_extra_the_quran_has_no_quote_tool(monkeypatch):
    monkeypatch.setattr(detectors, "has_quran_detector", lambda: False)
    assert "identify_quote" not in names(box(SourceType.QURAN))
    assert "identify_quote" in names(box())


def test_a_quoted_ayah_is_read_from_the_store(monkeypatch):
    monkeypatch.setattr(detectors, "quran_quotes", lambda text: [(2, 5), (2, 5), (2, 9)])
    toolbox = box(SourceType.QURAN)
    assert run(toolbox, "identify_quote", text="نص").startswith("[A1]")
    assert [r.ayat[0].aya for r in toolbox.found.values()] == [5, 9]


def test_context_adds_the_neighbouring_passages():
    toolbox = box(SourceType.QURAN)
    run(toolbox, "get_ayah", sura=2, aya=5)
    run(toolbox, "get_context", label="A1")
    assert [r.ayat[0].aya for r in toolbox.found.values()] == [5, 4, 6]


def test_a_quoted_hadith_found_word_for_word_needs_no_search(monkeypatch):
    monkeypatch.setattr(detectors, "hadith_quotes", lambda text: [SENTENCE])
    searcher = FakeSearcher(phrase=[HELD])
    toolbox = box(searcher=searcher)
    run(toolbox, "identify_quote", text=SENTENCE)
    assert (list(toolbox.found.values()), searcher.searched) == ([HELD], [])


def test_a_searched_record_counts_only_if_it_holds_the_quote(monkeypatch):
    monkeypatch.setattr(detectors, "hadith_quotes", lambda text: [SENTENCE + " جدا"])
    toolbox = box()
    run(toolbox, "identify_quote", text="نص")
    assert list(toolbox.found.values()) == [HELD]


def test_a_quote_that_no_stored_record_holds_adds_nothing(monkeypatch):
    monkeypatch.setattr(detectors, "hadith_quotes", lambda text: ["فتح التاجر دكانه قبل الظهر"])
    toolbox = box()
    assert run(toolbox, "identify_quote", text="نص") == prompts.NO_RESULTS
    assert toolbox.found == {}


def test_categories_are_browsed_and_searched():
    searcher = FakeSearcher()
    toolbox = box(searcher=searcher, grades=["صحيح"])
    assert run(toolbox, "browse_categories", parent=0) == "7: تصنيف"
    assert run(toolbox, "browse_categories", parent=7) == prompts.NO_RESULTS
    run(toolbox, "search_category", category=7, query="سؤال")
    assert searcher.searched[-1] == ("سؤال", {"grades": ["صحيح"], "categories": [7]})


@pytest.mark.parametrize(("category", "searched"), [(7, 1), (8, 0)])
def test_the_callers_categories_cannot_be_widened(category, searched):
    searcher = FakeSearcher()
    run(box(searcher=searcher, categories=[7]), "search_category", category=category, query="سؤال")
    assert len(searcher.searched) == searched


def test_the_detectors_map_surah_names_to_numbers():
    pytest.importorskip("quran_detector")
    numbers = detectors._sura_numbers()
    assert sorted(numbers.values()) == list(range(1, 115))

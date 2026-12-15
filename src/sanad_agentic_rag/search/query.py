"""Search. Ayat and hadith come back as separate lists, with stored text exactly as published.

A reference such as `2:255` is looked up directly. A query wrapped in quotes is matched word for
word, ignoring diacritics, punctuation and alef forms. Anything else is a hybrid of keyword and
vector search. Reference and phrase lookups need neither OpenSearch nor an API key.
"""

import re
from collections.abc import Sequence
from functools import cached_property

from opensearchpy import OpenSearch

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.models import (
    AyahText,
    Dataset,
    HadithResult,
    QuranResult,
    SearchMode,
    SearchResults,
    SourceRef,
    SourceType,
    UpstreamError,
)
from sanad_agentic_rag.normalize import (
    BASMALA,
    embedding_copy,
    has_basmala_prefix,
    matching_copy,
    without_basmala,
)
from sanad_agentic_rag.search.documents import passage_text
from sanad_agentic_rag.search.embed import Send, openai_send
from sanad_agentic_rag.search.index import SEARCH_INDEX, connect
from sanad_agentic_rag.search.ranking import (
    keyword_query,
    search_index,
    vector_query,
    weighted,
)
from sanad_agentic_rag.store import Store

# The setup chosen by the benchmark: see eval/report.md.
KEYWORD_FIELD = "text.trigram"
TAFSIR_NAME = "al-Muyassar"
_PUBLISHERS = {
    Dataset.QURAN_UTHMANI: "QuranEnc.com",
    Dataset.TAFSIR_MUYASSAR: "QuranEnc.com",
    Dataset.HADITH: "HadeethEnc.com",
}
_REFERENCE = re.compile(r"(\d{1,3})\s*:\s*(\d{1,3})")
_QUOTED = re.compile('«(.+)»|"(.+)"|“(.+)”', re.DOTALL)


def is_quoted(query: str) -> bool:
    """Whether the whole query is wrapped in quotes, asking for those exact words."""
    return bool(_QUOTED.fullmatch(query.strip()))


def _words(text: str) -> str:
    """The words of a text, spaced at both ends, so containment matches whole words only."""
    return f" {' '.join(re.findall(r'\w+', matching_copy(text)))} "


class Searcher:
    """Holds what is reused between searches. Close it, or use it in a `with` block."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        client: OpenSearch | None = None,
        send: Send | None = None,
        index: str = SEARCH_INDEX,
    ) -> None:
        self.settings = settings or Settings()
        if not self.settings.database_path.is_file():
            raise ValueError(
                f"no database at {self.settings.database_path}; run the ingest commands first"
            )
        self._store = Store(self.settings.database_path)
        self._client = client
        self._send = send
        self._index = index

    def __enter__(self) -> "Searcher":
        return self

    def __exit__(self, *exc: object) -> None:
        self._store.__exit__(*exc)

    def search(
        self,
        query: str,
        sources: Sequence[SourceType] | None = None,
        categories: Sequence[int] | None = None,
        grades: Sequence[str] | None = None,
        top_k: int | None = None,
    ) -> SearchResults:
        """`categories` and `grades` narrow the hadith list only; use `sources` to drop ayat.

        A category includes its sub-categories. A grade must equal the published text.
        """
        found = self.lookup(query, sources, categories, grades, top_k)
        if found is not None:
            return found
        query, wanted, top_k, filters = self._prepare(query, sources, categories, grades, top_k)
        quoted = _QUOTED.fullmatch(query)
        if quoted:
            query_text = next(group for group in quoted.groups() if group is not None)
            # A quoted phrase that was not found falls back to ordinary results.
            exact_match = False if _words(query_text).strip() else None
        else:
            query_text, exact_match = query, None
        lists = self._hybrid(query_text, wanted, filters, top_k)
        return SearchResults(query=query, mode=SearchMode.HYBRID, exact_match=exact_match, **lists)

    def lookup(
        self,
        query: str,
        sources: Sequence[SourceType] | None = None,
        categories: Sequence[int] | None = None,
        grades: Sequence[str] | None = None,
        top_k: int | None = None,
    ) -> SearchResults | None:
        """A reference or a found quoted phrase, answered without any model or API.

        None for anything else, including a quoted phrase that is not in the sources.
        """
        query, wanted, top_k, _ = self._prepare(query, sources, categories, grades, top_k)
        reference = _REFERENCE.fullmatch(embedding_copy(query))
        if reference:
            ayah = (int(reference[1]), int(reference[2]))
            if ayah not in self._passage_of:
                raise ValueError(f"no such ayah: {ayah[0]}:{ayah[1]}")
            found = (
                [self._quran_result(self._passage_of[ayah], matched=[ayah])]
                if SourceType.QURAN in wanted
                else []
            )
            return SearchResults(query=query, mode=SearchMode.REFERENCE, ayat=found)

        quoted = _QUOTED.fullmatch(query)
        if not quoted:
            return None
        phrase = _words(next(group for group in quoted.groups() if group is not None))
        if not phrase.strip():
            return None
        ayat = self._phrase_in_quran(phrase) if SourceType.QURAN in wanted else []
        hadith = (
            self._phrase_in_hadith(phrase, categories, grades)
            if SourceType.HADITH in wanted
            else []
        )
        if not (ayat or hadith):
            return None
        return SearchResults(
            query=query,
            mode=SearchMode.PHRASE,
            exact_match=True,
            ayat=ayat[:top_k],
            hadith=hadith[:top_k],
            total_ayat=len(ayat),
            total_hadith=len(hadith),
        )

    def _prepare(
        self,
        query: str,
        sources: Sequence[SourceType] | None,
        categories: Sequence[int] | None,
        grades: Sequence[str] | None,
        top_k: int | None,
    ) -> tuple[str, list[SourceType], int, list[dict]]:
        """The query and the options of a search, checked and in the form the rest uses."""
        query = query.strip()
        if not embedding_copy(query):
            raise ValueError("the query is empty")
        wanted = [SourceType(s) for s in (sources or list(SourceType))]
        top_k = self.settings.search_top_k if top_k is None else top_k
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        filters = []
        if categories:
            filters.append({"terms": {"category_ids": list(categories)}})
        if grades:
            filters.append({"terms": {"grade": list(grades)}})
        return query, wanted, top_k, filters

    def model_text(self, result: QuranResult | HadithResult) -> str:
        """The cleaned copy of a whole result, for a model to read. Never displayed."""
        if isinstance(result, HadithResult):
            return embedding_copy(f"{result.title} {result.text} {result.explanation or ''}")
        keys = [(ayah.sura, ayah.aya) for ayah in result.ayat]
        return passage_text(self._store, keys, result.tafsir, with_ayat=True)

    def neighbours(self, result: QuranResult) -> list[QuranResult]:
        """The passages just before and after this one, within its sura."""
        first, last = result.ayat[0], result.ayat[-1]
        keys = [(first.sura, first.aya - 1), (last.sura, last.aya + 1)]
        return [self._quran_result(self._passage_of[k]) for k in keys if k in self._passage_of]

    def subcategories(self, parent: int = 0) -> list[tuple[int, str]]:
        """The hadith categories directly under one, as ID and title. 0 gives the top ones."""
        return [(c.id, c.title) for c in self._store.iter_categories() if c.parent_id == parent]

    def category_within(self, category: int, allowed: Sequence[int]) -> bool:
        """Whether a category is one of `allowed` or lies under one of them."""
        return not self._with_parents([category]).isdisjoint(allowed)

    def _with_parents(self, categories: Sequence[int]) -> set[int]:
        parents = self._category_parents
        within: set[int] = set()
        for category in categories:
            while category in parents and category not in within:
                within.add(category)
                category = parents[category]
        return within

    @cached_property
    def _category_parents(self) -> dict[int, int]:
        return {c.id: c.parent_id for c in self._store.iter_categories()}

    def get_hadith(self, hadith_id: int) -> HadithResult:
        """One record by its number. Raises `ValueError` if there is none."""
        if not self._store.get_hadith(hadith_id):
            raise ValueError(f"no such hadith: {hadith_id}")
        return self._hadith_result(hadith_id)

    def hadith_notes(self, hadith_id: int) -> str:
        """The word meanings and benefits of one record, for a model to read. Never displayed."""
        hadith = self._store.get_hadith(hadith_id)
        if not hadith:
            raise ValueError(f"no such hadith: {hadith_id}")
        meanings = [" : ".join(w.model_dump().values()) for w in hadith.words_meanings or []]
        return embedding_copy(" ".join([*meanings, *(hadith.hints or [])]))

    def _hybrid(
        self, query: str, wanted: list[SourceType], filters: list[dict], top_k: int
    ) -> dict:
        # The query is sent to the embedding API and deliberately not cached on disk.
        model = self.settings.search_model
        if self._send is None:
            key = self.settings.embedding_api_key
            if not key:
                raise UpstreamError(
                    "SANAD_EMBEDDING_API_KEY is not set", "the embedding API is not set up"
                )
            self._send = openai_send(self.settings.embedding_base_url, key.get_secret_value())
        vector = self._send(model, [embedding_copy(query)])[0][0]
        if self._client is None:
            self._client = connect(self.settings.opensearch_url)

        lists: dict = {"ayat": [], "hadith": []}
        for kind in wanted:
            only = filters if kind is SourceType.HADITH else []
            keyword, nearest = (
                search_index(self._client, self._index, kind, each, only)
                for each in (keyword_query(KEYWORD_FIELD, query), vector_query(model, vector))
            )
            for unit, score in weighted(keyword, nearest)[:top_k]:
                key = unit.partition(":")[2]
                if kind is SourceType.QURAN:
                    sura, aya = map(int, key.split(":"))
                    passage = self._passage_of[sura, aya]
                    lists["ayat"].append(self._quran_result(passage, score=score))
                else:
                    lists["hadith"].append(self._hadith_result(int(key), score=score))
        return lists

    @cached_property
    def _passage_of(self) -> dict[tuple[int, int], tuple[tuple[int, int], ...]]:
        """Each ayah's passage: every ayah sharing its tafsir text."""
        passages: dict[str, list[tuple[int, int]]] = {}
        for tafsir in self._store.iter_tafsir():
            passages.setdefault(tafsir.text, []).append((tafsir.sura, tafsir.aya))
        return {ayah: tuple(keys) for keys in passages.values() for ayah in keys}

    @cached_property
    def _suras(self) -> dict[int, tuple[str, list[tuple[int, int, int]]]]:
        """Each sura's words as one string, with the span each ayah occupies in it."""
        suras: dict[int, tuple[str, list[tuple[int, int, int]]]] = {}
        for ayah in self._store.iter_ayat():
            if ayah.simple is None:
                raise ValueError("phrase search needs the quran-simple dataset")
            text, spans = suras.get(ayah.sura, (" ", []))
            words = _words(without_basmala(ayah.sura, ayah.aya, ayah.simple))[1:]
            spans.append((len(text), len(text) + len(words), ayah.aya))
            suras[ayah.sura] = (text + words, spans)
        return suras

    def _phrase_in_quran(self, phrase: str) -> list[QuranResult]:
        basmala = _words(BASMALA)
        # A quote may start with the basmala that the stored copy leaves out of ayah 1.
        opening = " " + phrase.removeprefix(basmala) if phrase.startswith(basmala) else ""
        matched: list[tuple[int, int]] = []
        for sura, (text, spans) in self._suras.items():
            found: list[tuple[int, int]] = []
            start = text.find(phrase)
            while start != -1:
                found.append((start, start + len(phrase)))
                start = text.find(phrase, start + 1)
            if opening.strip() and has_basmala_prefix(sura, 1) and text.startswith(opening):
                found.append((0, len(opening)))
            matched += [
                (sura, aya)
                for first, last, aya in spans
                # The surrounding spaces of a match do not count as touching an ayah.
                if any(first < end - 1 and begin + 1 < last for begin, end in found)
            ]

        by_passage: dict[tuple[tuple[int, int], ...], list[tuple[int, int]]] = {}
        for ayah in matched:
            by_passage.setdefault(self._passage_of[ayah], []).append(ayah)
        return [self._quran_result(p, matched=ayat) for p, ayat in by_passage.items()]

    @cached_property
    def _hadith_words(self) -> list[tuple[int, str]]:
        return [(hadith.id, _words(hadith.text)) for hadith in self._store.iter_hadith()]

    def _phrase_in_hadith(
        self, phrase: str, categories: Sequence[int] | None, grades: Sequence[str] | None
    ) -> list[HadithResult]:
        results = []
        for hadith_id, words in self._hadith_words:
            if phrase not in words:
                continue
            result = self._hadith_result(hadith_id)
            if grades and result.grade not in grades:
                continue
            if categories and self._with_parents(result.category_ids).isdisjoint(categories):
                continue
            results.append(result)
        return results

    def _source(self, dataset: Dataset) -> SourceRef:
        stamp = self._store.get_stamp(dataset)
        if not stamp:
            raise ValueError(f"the {dataset} dataset is not loaded")
        return SourceRef(
            dataset=dataset,
            attribution=f"Source: {_PUBLISHERS[dataset]}",
            version=stamp.version,
            retrieved=stamp.retrieved,
        )

    def _quran_result(
        self,
        passage: tuple[tuple[int, int], ...],
        *,
        score: float | None = None,
        matched: Sequence[tuple[int, int]] = (),
    ) -> QuranResult:
        ayat = []
        for sura, aya in passage:
            ayah = self._store.get_ayah(sura, aya)
            if not ayah or ayah.uthmani is None:
                raise ValueError(f"{sura}:{aya} has no Uthmani text; ingest quran-uthmani")
            ayat.append(AyahText(sura=sura, aya=aya, uthmani=ayah.uthmani))
        tafsir = self._store.get_tafsir(*passage[0])
        return QuranResult(
            ayat=ayat,
            tafsir_name=TAFSIR_NAME,
            tafsir=tafsir.text,
            tafsir_footnotes=tafsir.footnotes,
            matched=[f"{sura}:{aya}" for sura, aya in matched],
            score=score,
            sources=[
                self._source(Dataset.QURAN_UTHMANI),
                self._source(Dataset.TAFSIR_MUYASSAR),
            ],
        )

    def _hadith_result(self, hadith_id: int, *, score: float | None = None) -> HadithResult:
        hadith = self._store.get_hadith(hadith_id)
        if not hadith:
            raise ValueError(f"hadith {hadith_id} is indexed but not stored; run index again")
        return HadithResult(
            id=hadith.id,
            title=hadith.title,
            text=hadith.text,
            explanation=hadith.explanation,
            grade=hadith.grade,
            attribution=hadith.attribution,
            reference=hadith.reference,
            category_ids=hadith.category_ids,
            score=score,
            source=self._source(Dataset.HADITH),
        )


def search(
    query: str,
    sources: Sequence[SourceType] | None = None,
    categories: Sequence[int] | None = None,
    grades: Sequence[str] | None = None,
    top_k: int | None = None,
    *,
    settings: Settings | None = None,
) -> SearchResults:
    """One search. For many, keep a `Searcher` open."""
    with Searcher(settings) as searcher:
        return searcher.search(query, sources, categories, grades, top_k)

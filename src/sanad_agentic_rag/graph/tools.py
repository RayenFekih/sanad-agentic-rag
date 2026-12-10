"""The tools of the two researchers, and the labels for what they find.

A researcher is bound to one source: its tools reach no other. The caller's hadith filters are
applied here, so a model cannot widen them.
"""

import json
from itertools import chain, zip_longest

from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.model import tool
from sanad_agentic_rag.models import HadithResult, QuranResult, SearchResults, SourceType
from sanad_agentic_rag.search.query import Searcher

Result = QuranResult | HadithResult

_STRING = {"type": "string"}
_INTEGER = {"type": "integer"}


def submit_tool() -> dict:
    return tool(
        "submit",
        prompts.SUBMIT_TOOL,
        {
            "status": {
                "type": "string",
                "enum": ["answered", "insufficient_evidence", "ruling_requested"],
            },
            "selected": {"type": "array", "items": _STRING},
        },
    )


def _key(result: Result) -> int | tuple[int, int]:
    if isinstance(result, HadithResult):
        return result.id
    return result.ayat[0].sura, result.ayat[0].aya


class Toolbox:
    def __init__(self, searcher: Searcher, source: SourceType, filters: dict) -> None:
        self._searcher = searcher
        self._source = source
        self._filters = {k: v for k, v in filters.items() if k != "sources"}
        self._prefix = "A" if source is SourceType.QURAN else "H"
        self._labels: dict[int | tuple[int, int], str] = {}
        self.found: dict[str, Result] = {}
        """Labels to records. A model cannot submit a record that is not in here."""

    def definitions(self) -> list[dict]:
        if self._source is SourceType.QURAN:
            search = tool("search_ayat", prompts.SEARCH_AYAT_TOOL, {"query": _STRING})
            fetch = tool("get_ayah", prompts.GET_AYAH_TOOL, {"sura": _INTEGER, "aya": _INTEGER})
        else:
            search = tool("search_hadith", prompts.SEARCH_HADITH_TOOL, {"query": _STRING})
            fetch = tool("get_hadith", prompts.GET_HADITH_TOOL, {"label": _STRING})
        phrase = tool("find_phrase", prompts.FIND_PHRASE_TOOL, {"words": _STRING})
        return [search, phrase, fetch, submit_tool()]

    def seed(self, queries: list[str]) -> str:
        """The first searches. The best of each query comes before the second best of any."""
        lists = []
        for number, query in enumerate(queries):
            try:
                lists.append(self._results(self._search(query)))
            except ValueError:
                # The question itself comes first and must work. A planner's query may not.
                if not number:
                    raise
        ranked = chain.from_iterable(zip_longest(*lists))
        return self._add([result for result in ranked if result is not None])

    def run(self, name: str, arguments: str) -> str:
        """What the model reads back. A bad call is explained to it, not raised."""
        try:
            given = json.loads(arguments)
            if name in ("search_ayat", "search_hadith"):
                return self._add(self._results(self._search(given["query"])))
            if name == "find_phrase":
                return self._add(self._phrase(given["words"]))
            if name == "get_ayah":
                reference = f"{int(given['sura'])}:{int(given['aya'])}"
                return self._add(self._results(self._search(reference)))
            result = self.found[given["label"]]
            return self._searcher.hadith_notes(result.id) or prompts.NO_RESULTS
        except (ValueError, KeyError, TypeError) as error:
            return prompts.TOOL_ERROR.format(error=error)

    def _search(self, query: str) -> SearchResults:
        return self._searcher.search(query, sources=[self._source], **self._filters)

    def _phrase(self, words: str) -> list[Result]:
        words = " ".join(words.translate(str.maketrans("", "", '«»"“”')).split())
        found = self._searcher.lookup(f"«{words}»", sources=[self._source], **self._filters)
        return self._results(found) if found else []

    def _results(self, found: SearchResults) -> list[Result]:
        return list(found.ayat if self._source is SourceType.QURAN else found.hadith)

    def _add(self, results: list[Result]) -> str:
        """Label what is new and list it; name what was already listed."""
        new, known = [], []
        for result in results:
            key = _key(result)
            if key in self._labels:
                known.append(self._labels[key])
                continue
            label = f"{self._prefix}{len(self.found) + 1}"
            self._labels[key], self.found[label] = label, result
            new.append(self._entry(label, result))
        if known:
            new.append(prompts.ALREADY_SHOWN.format(labels=", ".join(dict.fromkeys(known))))
        return "\n\n".join(new) or prompts.NO_RESULTS

    def _entry(self, label: str, result: Result) -> str:
        lines = [f"[{label}] {self._searcher.model_text(result)}"]
        if isinstance(result, HadithResult):
            # A missing grade or attribution is left out, never filled in.
            if result.grade:
                lines.append(prompts.EVIDENCE_GRADE.format(grade=result.grade))
            if result.attribution:
                lines.append(prompts.EVIDENCE_ATTRIBUTION.format(attribution=result.attribution))
        return "\n".join(lines)

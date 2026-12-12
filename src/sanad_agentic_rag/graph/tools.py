"""The tools of the two researchers, and the labels for what they find.

A researcher is bound to one source: its tools reach no other. The caller's hadith filters are
applied here, so a model cannot widen them.
"""

import json
import re
from itertools import chain, zip_longest

from sanad_agentic_rag.graph import detectors, prompts
from sanad_agentic_rag.graph.model import tool
from sanad_agentic_rag.models import HadithResult, QuranResult, SearchResults, SourceType
from sanad_agentic_rag.normalize import matching_copy
from sanad_agentic_rag.search.query import Searcher

Result = QuranResult | HadithResult

MAX_QUOTE_MATCHES = 10
"""A common phrase occurs in many places."""
SHARED_WORDING = 0.5
"""How much of a quotation a searched record must share to count as holding it."""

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


def _holds(text: str, quote: str) -> bool:
    """Whether enough of the quote's word triples occur in the text."""
    words = [re.findall(r"\w+", matching_copy(part)) for part in (quote, text)]
    quoted, held = ({tuple(w[i : i + 3]) for i in range(len(w) - 2)} for w in words)
    return bool(quoted) and len(quoted & held) / len(quoted) >= SHARED_WORDING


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
        """The tools of this researcher, `submit` last."""
        phrase = tool("find_phrase", prompts.FIND_PHRASE_TOOL, {"words": _STRING})
        quote = tool("identify_quote", prompts.IDENTIFY_QUOTE_TOOL, {"text": _STRING})
        if self._source is SourceType.QURAN:
            tools = [
                tool("search_ayat", prompts.SEARCH_AYAT_TOOL, {"query": _STRING}),
                phrase,
                tool("get_ayah", prompts.GET_AYAH_TOOL, {"sura": _INTEGER, "aya": _INTEGER}),
                tool("get_context", prompts.GET_CONTEXT_TOOL, {"label": _STRING}),
                *([quote] if detectors.has_quran_detector() else []),
            ]
        else:
            tools = [
                tool("search_hadith", prompts.SEARCH_HADITH_TOOL, {"query": _STRING}),
                phrase,
                tool("get_hadith", prompts.GET_HADITH_TOOL, {"label": _STRING}),
                tool("browse_categories", prompts.BROWSE_TOOL, {"parent": _INTEGER}),
                tool(
                    "search_category",
                    prompts.SEARCH_CATEGORY_TOOL,
                    {"category": _INTEGER, "query": _STRING},
                ),
                quote,
            ]
        return [*tools, submit_tool()]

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
            match name:
                case "search_ayat" | "search_hadith":
                    return self._add(self._results(self._search(given["query"])))
                case "find_phrase":
                    return self._add(self._phrase(given["words"]))
                case "get_ayah":
                    reference = f"{int(given['sura'])}:{int(given['aya'])}"
                    return self._add(self._results(self._search(reference)))
                case "get_context":
                    return self._add(self._searcher.neighbours(self.found[given["label"]]))
                case "get_hadith":
                    notes = self._searcher.hadith_notes(self.found[given["label"]].id)
                    return notes or prompts.NO_RESULTS
                case "browse_categories":
                    children = self._searcher.subcategories(int(given["parent"]))
                    return "\n".join(f"{i}: {title}" for i, title in children) or prompts.NO_RESULTS
                case "search_category":
                    return self._add(self._in_category(int(given["category"]), given["query"]))
                case "identify_quote":
                    return self._add(self._quoted(given["text"]))
                case _:
                    return prompts.NOT_AVAILABLE
        except (ValueError, KeyError, TypeError) as error:
            return prompts.TOOL_ERROR.format(error=error)

    def _in_category(self, category: int, query: str) -> list[Result]:
        allowed = self._filters.get("categories")
        if allowed and not self._searcher.category_within(category, allowed):
            raise ValueError(f"category {category} is outside the categories asked for")
        filters = {**self._filters, "categories": [category]}
        return self._results(self._searcher.search(query, sources=[self._source], **filters))

    def _quoted(self, text: str) -> list[Result]:
        """The stored records that hold what the text quotes, if there are any."""
        found: list[Result] = []
        if self._source is SourceType.QURAN:
            for sura, aya in detectors.quran_quotes(text)[:MAX_QUOTE_MATCHES]:
                found += self._results(self._search(f"{sura}:{aya}"))
            return found
        for quote in detectors.hadith_quotes(text):
            # The stored wording may differ a little from the quotation, so search too.
            found += self._phrase(quote) or [
                r for r in self._results(self._search(quote)) if _holds(r.text, quote)
            ]
        return found[:MAX_QUOTE_MATCHES]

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
        for key, result in {_key(r): r for r in results}.items():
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
        return entry(self._searcher, label, result)


def entry(searcher: Searcher, label: str, result: Result) -> str:
    """A result as a model reads it: label, text, and the grade and source if there are any."""
    lines = [f"[{label}] {searcher.model_text(result)}"]
    if isinstance(result, HadithResult):
        # A missing grade or attribution is left out, never filled in.
        if result.grade:
            lines.append(prompts.EVIDENCE_GRADE.format(grade=result.grade))
        if result.attribution:
            lines.append(prompts.EVIDENCE_ATTRIBUTION.format(attribution=result.attribution))
    return "\n".join(lines)

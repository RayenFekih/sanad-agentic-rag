"""A fake model and fixed search results: no services, no API calls."""

import json

import pytest

from sanad_agentic_rag.answer import prompts
from sanad_agentic_rag.answer.graph import Answerer
from sanad_agentic_rag.answer.model import Reply
from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.models import (
    AyahText,
    HadithResult,
    QuranResult,
    SearchMode,
    SearchResults,
    SourceRef,
)

SOURCE = SourceRef(dataset="hadith", attribution="a", version="1", retrieved="unknown")
AYAH = QuranResult(
    ayat=[AyahText(sura=2, aya=1, uthmani=" نص العرض ")],
    tafsir_name="t",
    tafsir="شرح",
    sources=[SOURCE],
)
HADITH = HadithResult(id=1, title="عنوان", text="ذَهَبَ الوَلَدُ", source=SOURCE)


class FakeSearcher:
    def __init__(self, mode=SearchMode.HYBRID, ayat=(AYAH,), hadith=(HADITH,)):
        self.found = SearchResults(query="q", mode=mode, ayat=list(ayat), hadith=list(hadith))

    def search(self, query, **filters):
        return self.found

    def model_text(self, result):
        return "نص"

    def __exit__(self, *exc):
        pass


def ask(*replies: str, searcher: FakeSearcher | None = None):
    sent: list[list[dict]] = []

    def chat(model, messages, response_format):
        sent.append(messages)
        return Reply(content=replies[len(sent) - 1], prompt_tokens=10, completion_tokens=2)

    settings = Settings(_env_file=None)
    with Answerer(settings, searcher=searcher or FakeSearcher(), chat=chat) as answerer:
        return answerer.answer("q"), sent


def reply(status: str, *selected: str) -> str:
    return json.dumps({"status": status, "selected": list(selected)})


def test_selected_evidence_is_returned_as_stored():
    found, sent = ask(reply("answered", "H1", "A1"))
    assert (found.status, found.message, len(sent)) == ("answered", None, 1)
    assert found.ayat == [AYAH]
    assert found.hadith == [HADITH]
    assert (found.prompt_tokens, found.completion_tokens) == (10, 2)
    # A missing grade is not mentioned to the model at all.
    assert prompts.EVIDENCE_GRADE.split(":")[0] not in sent[0][1]["content"]


@pytest.mark.parametrize(
    ("status", "selected", "message"),
    [
        ("insufficient_evidence", [], prompts.INSUFFICIENT_MESSAGE),
        ("ruling_requested", ["H1"], prompts.RULING_MESSAGE),
    ],
)
def test_other_statuses_carry_a_fixed_message(status, selected, message):
    found, _ = ask(reply(status, *selected))
    assert (found.status, found.message) == (status, message)
    assert (found.ayat, len(found.hadith)) == ([], len(selected))


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "not json",
        reply("answered", "H9"),
        reply("answered", "H1", "H1"),
        reply("answered"),
        reply("insufficient_evidence", "H1"),
        reply("failed"),
    ],
)
def test_invalid_output_is_retried_once(bad):
    found, sent = ask(bad, reply("answered", "A1"))
    assert (found.status, found.attempts, len(sent[1])) == ("answered", 2, 4)


def test_two_invalid_outputs_leave_unreviewed_search_results():
    found, sent = ask("", "")
    assert (found.status, len(sent)) == ("failed", 2)
    assert (found.ayat, found.hadith) == ([AYAH], [HADITH])


@pytest.mark.parametrize(
    ("searcher", "status"),
    [
        (FakeSearcher(SearchMode.REFERENCE, hadith=()), "answered"),
        (FakeSearcher(SearchMode.PHRASE), "answered"),
        (FakeSearcher(ayat=(), hadith=()), "insufficient_evidence"),
    ],
)
def test_lookups_and_empty_searches_call_no_model(searcher, status):
    found, sent = ask(searcher=searcher)
    assert (found.status, found.model, sent) == (status, None, [])

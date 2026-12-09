"""A fake model and fixed search results: no services, no API calls."""

import json

import pytest

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.answerer import Answerer
from sanad_agentic_rag.graph.model import Reply, Verdict
from sanad_agentic_rag.models import (
    AyahText,
    HadithResult,
    QuranResult,
    Route,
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
        self.searched = False

    def lookup(self, query, **filters):
        self.looked_up = True
        return None if self.found.mode is SearchMode.HYBRID else self.found

    def search(self, query, **filters):
        self.searched = True
        return self.found

    def model_text(self, result):
        return "نص"

    def __exit__(self, *exc):
        pass


def ask(*replies: str, searcher: FakeSearcher | None = None, route: str = "search"):
    sent: list[list[dict]] = []
    routed: list[str] = []

    def chat(model, messages, response_format):
        sent.append(messages)
        return Reply(content=replies[len(sent) - 1], prompt_tokens=10, completion_tokens=2)

    def router(model, state, question):
        routed.append(state)
        return Verdict(choice=route, probabilities={route: 0.9}, confidence=0.8, input_tokens=7)

    searcher = searcher or FakeSearcher()
    settings = Settings(_env_file=None)
    with Answerer(settings, searcher=searcher, router=router, chat=chat) as answerer:
        found = answerer.answer(" q ")
    return found, sent, routed, searcher


def reply(status: str, *selected: str) -> str:
    return json.dumps({"status": status, "selected": list(selected)})


def test_selected_evidence_is_returned_as_stored():
    found, sent, routed, _ = ask(reply("answered", "H1", "A1"))
    assert (found.status, found.message, len(sent)) == ("answered", None, 1)
    assert found.ayat == [AYAH]
    assert found.hadith == [HADITH]
    assert (found.prompt_tokens, found.completion_tokens, found.router_tokens) == (10, 2, 7)
    assert (found.route, found.route_confidence, found.query, routed) == (
        Route.SEARCH,
        0.8,
        "q",
        ["q"],
    )
    # A missing grade is not mentioned to the model at all.
    assert prompts.EVIDENCE_GRADE.split(":")[0] not in sent[0][1]["content"]


@pytest.mark.parametrize(
    ("status", "selected", "message"),
    [
        ("insufficient_evidence", [], prompts.INSUFFICIENT_MESSAGE),
        ("ruling_requested", [], prompts.RULING_MESSAGE),
    ],
)
def test_other_statuses_carry_a_fixed_message(status, selected, message):
    found, *_ = ask(reply(status, *selected))
    assert (found.status, found.message) == (status, message)
    assert (found.ayat, found.hadith) == ([], [])


def test_the_selectors_ruling_backstop_shows_no_texts_even_if_it_listed_some():
    found, *_ = ask(reply("ruling_requested", "H1"))
    assert (found.status, found.ayat, found.hadith, found.retrieved) == (
        "ruling_requested",
        [],
        [],
        [],
    )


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
    found, sent, *_ = ask(bad, reply("answered", "A1"))
    assert (found.status, found.attempts, len(sent[1])) == ("answered", 2, 4)


def test_two_invalid_outputs_leave_unreviewed_search_results():
    found, sent, *_ = ask("", "")
    assert (found.status, len(sent)) == ("failed", 2)
    assert (found.ayat, found.hadith) == ([AYAH], [HADITH])


@pytest.mark.parametrize(
    ("searcher", "status"),
    [
        (FakeSearcher(SearchMode.REFERENCE, hadith=()), "answered"),
        (FakeSearcher(SearchMode.PHRASE), "answered"),
    ],
)
def test_lookups_call_no_model_at_all(searcher, status):
    found, sent, routed, _ = ask(searcher=searcher)
    assert (found.status, found.model, found.route, sent, routed) == (status, None, None, [], [])


def test_an_empty_search_is_insufficient_without_asking_the_selector():
    found, sent, *_ = ask(searcher=FakeSearcher(ayat=(), hadith=()))
    assert (found.status, found.message, found.model, sent) == (
        "insufficient_evidence",
        prompts.INSUFFICIENT_MESSAGE,
        None,
        [],
    )


@pytest.mark.parametrize(
    ("route", "status", "message"),
    [
        ("personal_ruling", "ruling_requested", prompts.RULING_MESSAGE),
        ("out_of_scope", "out_of_scope", prompts.OUT_OF_SCOPE_MESSAGE),
        ("writing_request", "writing_requested", prompts.WRITING_MESSAGE),
        ("distress", "distress", prompts.DISTRESS_MESSAGE),
        ("greeting", "greeting", prompts.GREETING_MESSAGE),
        ("injection", "injection", prompts.INJECTION_MESSAGE),
    ],
)
def test_refused_routes_search_nothing_and_show_no_texts(route, status, message):
    found, sent, _, searcher = ask(route=route)
    assert (found.status, found.message, found.route) == (status, message, route)
    assert (found.ayat, found.hadith, found.retrieved) == ([], [], [])
    assert (found.mode, found.model, sent, searcher.searched) == (None, None, [], False)


def test_a_general_ruling_is_answered_with_the_note():
    found, *_ = ask(reply("answered", "A1"), route="general_ruling")
    assert (found.status, found.message, found.ayat) == (
        "answered",
        prompts.GENERAL_RULING_NOTE,
        [AYAH],
    )


def test_the_note_is_not_added_when_nothing_was_found():
    found, *_ = ask(reply("insufficient_evidence"), route="general_ruling")
    assert found.message == prompts.INSUFFICIENT_MESSAGE


def test_an_unknown_route_fails_without_searching():
    found, sent, _, searcher = ask(route="fatwa")
    assert (found.status, found.message, found.route) == (
        "failed",
        prompts.ROUTE_FAILED_MESSAGE,
        None,
    )
    assert (found.ayat, found.hadith, sent, searcher.searched) == ([], [], [], False)


def test_every_route_has_a_description_for_the_router():
    assert set(prompts.ROUTE_CRITERIA) == {route.value for route in Route}


def test_texts_for_studio_are_the_selected_records_as_stored():
    from sanad_agentic_rag.graph.build import graph
    from sanad_agentic_rag.graph.nodes import Context

    def chat(model, messages, response_format):
        return Reply(content=reply("answered", "H1", "A1"))

    def router(model, state, question):
        return Verdict(choice="search", probabilities={}, confidence=1)

    context = Context(Settings(_env_file=None), FakeSearcher(), router, chat)
    texts = graph.invoke({"query": "q"}, context=context)["texts"]
    assert [t["kind"] for t in texts] == ["quran", "hadith"]
    assert texts[0]["ayat"] == [{"ref": "2:1", "text": " نص العرض "}]
    assert texts[1]["text"] == HADITH.text and texts[1]["grade"] is None
    assert texts[1]["source"] == "a (version 1)"

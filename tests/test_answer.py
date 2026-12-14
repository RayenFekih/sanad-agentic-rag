"""Fake models and fixed search results: no services, no API calls."""

import json

import pytest

from sanad_agentic_rag.config import PRESETS, Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.answerer import Answerer
from sanad_agentic_rag.graph.model import Reply, ToolCall, Turn, Verdict
from sanad_agentic_rag.models import (
    AyahText,
    Effort,
    HadithResult,
    QuranResult,
    Route,
    SearchMode,
    SearchResults,
    SourceRef,
    SourceType,
)

SOURCE = SourceRef(dataset="hadith", attribution="a", version="1", retrieved="unknown")
AYAH = QuranResult(
    ayat=[AyahText(sura=2, aya=1, uthmani=" نص العرض ")],
    tafsir_name="t",
    tafsir="شرح",
    sources=[SOURCE],
)
HADITH = HadithResult(id=1, title="عنوان", text="ذَهَبَ الوَلَدُ", source=SOURCE)
SECOND = HadithResult(id=2, title="عنوان آخر", text="قرأ الطالب", source=SOURCE)


class FakeSearcher:
    def __init__(self, mode=SearchMode.HYBRID, ayat=(AYAH,), hadith=(HADITH,)):
        self.mode, self.ayat, self.hadith = mode, list(ayat), list(hadith)
        self.searched: list[tuple[str, tuple, dict]] = []

    def _found(self, sources, ayat, hadith) -> SearchResults:
        wanted = sources or list(SourceType)
        return SearchResults(
            query="q",
            mode=self.mode,
            ayat=ayat if SourceType.QURAN in wanted else [],
            hadith=hadith if SourceType.HADITH in wanted else [],
        )

    def lookup(self, query, sources=None, **filters):
        if self.mode is SearchMode.HYBRID:
            return None
        return self._found(sources, self.ayat, self.hadith)

    def search(self, query, sources=None, **filters):
        self.searched.append((query, tuple(sources), filters))
        if query == "المزيد":
            return self._found(sources, [], [SECOND])
        return self._found(sources, self.ayat, self.hadith)

    def model_text(self, result):
        return "نص"

    def hadith_notes(self, hadith_id):
        return f"فوائد {hadith_id}"

    def __exit__(self, *exc):
        pass


def call(name: str, **arguments) -> ToolCall:
    return ToolCall(id=name, name=name, arguments=json.dumps(arguments, ensure_ascii=False))


def submit(status: str, *selected: str) -> ToolCall:
    return call("submit", status=status, selected=list(selected))


class FakeAgent:
    """Plays each researcher's turns in order. A turn is a list of tool calls."""

    def __init__(self, quran, hadith):
        self.script = {"A": list(quran), "H": list(hadith)}
        self.sent: dict[str, list[tuple[list[dict], list[str]]]] = {"A": [], "H": []}

    def __call__(self, model, messages, tools):
        # The researchers run in parallel, so each is told apart by its system prompt.
        who = "A" if messages[0]["content"].startswith(prompts.QURAN_SYSTEM) else "H"
        self.sent[who].append((list(messages), [t["function"]["name"] for t in tools]))
        calls = self.script[who][len(self.sent[who]) - 1]
        return Turn(calls=calls, prompt_tokens=10, completion_tokens=2)


def ask(
    quran=None,
    hadith=None,
    *,
    searcher: FakeSearcher | None = None,
    route: str = "search",
    query: str = " q ",
    sources=None,
    settings: dict | None = None,
    reviews: list[str] | None = None,
    effort: str | None = None,
    **filters,
):
    """The reviewer is off unless `reviews`, the replies it gets in turn, are given."""
    agent = FakeAgent(
        quran if quran is not None else [[submit("answered", "A1")]],
        hadith if hadith is not None else [[submit("answered", "H1")]],
    )
    planned: list[list[dict]] = []
    agent.reviewed = []

    def chat(model, messages, response_format):
        if response_format["json_schema"]["name"] == "review":
            agent.reviewed.append(messages)
            content = reviews[len(agent.reviewed) - 1]
            return Reply(content=content, prompt_tokens=4, completion_tokens=1)
        planned.append(messages)
        return Reply(content="{}", prompt_tokens=5, completion_tokens=1)

    def router(model, state, question):
        return Verdict(choice=route, probabilities={route: 0.9}, confidence=0.8, input_tokens=7)

    searcher = searcher or FakeSearcher()
    # The reviewer is pinned off unless replies are given, so an effort level cannot turn it on.
    pinned = {} if reviews is not None else {"review_enabled": False}
    config = Settings(_env_file=None, **(pinned | (settings or {})))
    with Answerer(config, searcher=searcher, router=router, chat=chat, agent=agent) as answerer:
        found = answerer.answer(query, sources, effort=effort, **filters)
    return found, agent, searcher, planned


def test_each_researcher_returns_its_own_sources_records_as_stored():
    found, agent, searcher, planned = ask()
    assert (found.status, found.message, found.route) == ("answered", None, Route.SEARCH)
    assert (found.ayat, found.hadith) == ([AYAH], [HADITH])
    assert (found.turns, found.retries, found.router_tokens) == (2, 0, 7)
    assert (found.prompt_tokens, found.completion_tokens, found.planner_tokens) == (25, 5, 6)
    assert found.plan == {"quran": ["q"], "hadith": ["q"]}
    assert {sources for _, sources, _ in searcher.searched} == {("quran",), ("hadith",)}
    assert len(planned) == 1
    # A missing grade is not mentioned to the model at all.
    assert prompts.EVIDENCE_GRADE.split(":")[0] not in agent.sent["H"][0][0][1]["content"]


def test_the_hadith_selection_puts_the_better_grade_first():
    hasan = HADITH.model_copy(update={"grade": "حسن"})
    sahih = SECOND.model_copy(update={"grade": "صحيح"})
    found, *_ = ask(
        hadith=[[submit("answered", "H1", "H2")]], searcher=FakeSearcher(hadith=(hasan, sahih))
    )
    assert found.hadith == [sahih, hasan]


def test_only_the_allowed_sources_get_a_researcher():
    found, agent, *_ = ask(sources=[SourceType.HADITH])
    assert (found.ayat, found.hadith, agent.sent["A"]) == ([], [HADITH], [])


def test_a_researcher_can_search_again_and_submit_what_that_found():
    found, agent, searcher, _ = ask(
        hadith=[[call("search_hadith", query="المزيد")], [submit("answered", "H2", "H1")]],
        grades=["صحيح"],
    )
    assert found.hadith == [SECOND, HADITH]
    assert found.retrieved == [AYAH, HADITH, SECOND]
    assert [(u.source, u.name) for u in found.tool_calls] == [("hadith", "search_hadith")]
    # The tool's result went back to the model, and the caller's filter still applied.
    assert agent.sent["H"][1][0][-1]["content"].startswith("[H2]")
    assert searcher.searched[-1][2]["grades"] == ["صحيح"]


def test_a_tool_reaches_only_its_own_source():
    found, agent, searcher, _ = ask(
        quran=[[call("search_hadith", query="المزيد")], [submit("answered", "A1")]]
    )
    assert agent.sent["A"][1][0][-1]["content"] == prompts.NOT_AVAILABLE
    assert "المزيد" not in [query for query, *_ in searcher.searched]
    assert (found.status, found.retries, found.tool_calls) == ("answered", 1, [])


def test_notes_are_read_by_label_and_a_bad_call_is_explained():
    _, agent, *_ = ask(
        hadith=[
            [call("get_hadith", label="H1")],
            [call("get_hadith", label="H9")],
            [submit("answered", "H1")],
        ]
    )
    assert agent.sent["H"][1][0][-1]["content"] == "فوائد 1"
    assert agent.sent["H"][2][0][-1]["content"].startswith(prompts.TOOL_ERROR.split(":")[0])


@pytest.mark.parametrize(
    ("limits", "turns"),
    [
        ({"max_tool_calls": 1}, [[call("search_hadith", query="المزيد")]]),
        ({"max_tool_calls": 0}, []),
        ({"research_token_budget": 20}, [[call("search_hadith", query="المزيد")]]),
    ],
)
def test_at_a_limit_only_submit_is_offered(limits, turns):
    found, agent, *_ = ask(hadith=[*turns, [submit("answered", "H1")]], settings=limits)
    assert agent.sent["H"][-1][1] == ["submit"]
    assert found.status == "answered"


def test_calls_beyond_the_limit_in_one_turn_are_not_run():
    two = [call("search_hadith", query="المزيد"), call("find_phrase", words="قرأ")]
    found, *_ = ask(hadith=[two, [submit("answered", "H1")]], settings={"max_tool_calls": 1})
    assert [u.name for u in found.tool_calls] == ["search_hadith"]


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [submit("answered", "H9")],
        [submit("answered", "H1", "H1")],
        [submit("answered")],
        [submit("insufficient_evidence", "H1")],
        [submit("failed")],
        [submit("answered", "A1")],
    ],
)
def test_an_invalid_submission_is_retried_once(bad):
    found, *_ = ask(hadith=[bad, [submit("answered", "H1")]])
    assert (found.status, found.hadith, found.retries) == ("answered", [HADITH], 1)


def test_one_answer_is_enough_even_if_the_other_researcher_fails():
    found, *_ = ask(hadith=[[], []])
    assert (found.status, found.ayat, found.hadith) == ("answered", [AYAH], [])


def test_when_every_researcher_fails_the_results_are_shown_unreviewed():
    found, *_ = ask(quran=[[], []], hadith=[[], []])
    assert (found.status, found.message) == ("failed", prompts.FAILED_MESSAGE)
    assert (found.ayat, found.hadith) == ([AYAH], [HADITH])


def test_a_failure_without_an_answer_elsewhere_lists_nothing():
    found, *_ = ask(quran=[[submit("insufficient_evidence")]], hadith=[[], []])
    assert (found.status, found.message) == ("failed", prompts.PARTIAL_FAILED_MESSAGE)
    assert (found.ayat, found.hadith) == ([], [])


def test_both_insufficient():
    empty = [[submit("insufficient_evidence")]]
    found, *_ = ask(quran=empty, hadith=empty, route="general_ruling")
    assert (found.status, found.message) == ("insufficient_evidence", prompts.INSUFFICIENT_MESSAGE)
    assert (found.ayat, found.hadith) == ([], [])


def test_either_researchers_ruling_backstop_shows_no_texts():
    found, *_ = ask(hadith=[[submit("ruling_requested", "H1")]])
    assert (found.status, found.message) == ("ruling_requested", prompts.RULING_MESSAGE)
    assert (found.ayat, found.hadith, found.retrieved) == ([], [], [])


@pytest.mark.parametrize("mode", [SearchMode.REFERENCE, SearchMode.PHRASE])
def test_lookups_call_no_model_at_all(mode):
    found, agent, _, planned = ask(searcher=FakeSearcher(mode))
    assert (found.status, found.model, found.route, planned) == ("answered", None, None, [])
    assert agent.sent == {"A": [], "H": []}


def test_a_quoted_phrase_that_was_not_found_says_so_and_is_not_planned():
    found, _, _, planned = ask(query="«q»")
    assert (found.exact_match, planned, found.plan["hadith"]) == (False, [], ["«q»"])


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
    found, agent, searcher, planned = ask(route=route)
    assert (found.status, found.message, found.route) == (status, message, route)
    assert (found.ayat, found.hadith, found.retrieved) == ([], [], [])
    assert (found.mode, found.model, searcher.searched, planned) == (None, None, [], [])


def test_a_general_ruling_is_answered_with_the_note():
    found, *_ = ask(route="general_ruling")
    assert (found.status, found.message) == ("answered", prompts.GENERAL_RULING_NOTE)


def test_an_unknown_route_fails_without_searching():
    found, _, searcher, _ = ask(route="fatwa")
    assert (found.status, found.message, found.route) == (
        "failed",
        prompts.ROUTE_FAILED_MESSAGE,
        None,
    )
    assert (found.ayat, found.hadith, searcher.searched) == ([], [], [])


def test_every_route_has_a_description_for_the_router():
    assert set(prompts.ROUTE_CRITERIA) == {route.value for route in Route}


def test_texts_for_studio_are_the_selected_records_as_stored():
    from sanad_agentic_rag.graph.build import graph
    from sanad_agentic_rag.graph.nodes import Context

    def chat(model, messages, response_format):
        return Reply(content="{}")

    def router(model, state, question):
        return Verdict(choice="search", probabilities={}, confidence=1)

    agent = FakeAgent([[submit("answered", "A1")]], [[submit("answered", "H1")]])
    context = Context(Settings(_env_file=None), FakeSearcher(), router, chat, agent)
    texts = graph.invoke({"query": "q"}, context=context)["texts"]
    assert [t["kind"] for t in texts] == ["quran", "hadith"]
    assert texts[0]["ayat"] == [{"ref": "2:1", "text": " نص العرض "}]
    assert texts[1]["text"] == HADITH.text and texts[1]["grade"] is None
    assert texts[1]["source"] == "a (version 1)"


def want(source="hadith", query="المزيد", reason="يوضح المعنى") -> dict:
    return {"source": source, "query": query, "reason": reason}


def verdict(*followups: dict) -> str:
    return json.dumps({"enough": not followups, "followups": list(followups)}, ensure_ascii=False)


def test_a_reviewer_that_finds_enough_adds_nothing_but_its_own_tokens():
    found, agent, *_ = ask(reviews=[verdict()])
    assert (found.ayat, found.hadith) == ([AYAH], [HADITH])
    assert found.review.enough and not found.review.failed
    assert (found.review.followups, found.review.rounds, found.review.tokens) == ([], 0, 5)
    assert (found.prompt_tokens, found.completion_tokens) == (29, 6)
    assert found.followup_retrieved == []
    assert len(agent.reviewed) == 1


def test_a_follow_up_goes_to_that_researcher_and_its_records_are_added():
    found, agent, searcher, _ = ask(
        hadith=[[submit("answered", "H1")], [submit("answered", "H1")]],
        reviews=[verdict(want())],
    )
    assert (found.ayat, found.hadith) == ([AYAH], [HADITH, SECOND])
    assert [(f.source, f.query) for f in found.review.followups] == [("hadith", "المزيد")]
    assert (found.review.rounds, found.review.enough) == (1, False)
    assert found.followup_retrieved == [SECOND]
    assert ("المزيد", ("hadith",), searcher.searched[-1][2]) in searcher.searched
    # The follow-up researcher is told why, and the reviewer is not asked again.
    assert (
        prompts.FOLLOWUP_REASON.format(reason="يوضح المعنى") in agent.sent["H"][1][0][1]["content"]
    )
    assert len(agent.reviewed) == 1
    assert found.turns == 3


def test_a_follow_up_that_finds_nothing_never_replaces_what_was_found():
    found, *_ = ask(
        hadith=[[submit("answered", "H1")], [submit("insufficient_evidence")]],
        reviews=[verdict(want())],
    )
    assert (found.status, found.hadith) == ("answered", [HADITH])
    assert found.review.followups


def test_a_source_that_found_nothing_can_be_answered_by_a_follow_up():
    found, *_ = ask(
        hadith=[[submit("insufficient_evidence")], [submit("answered", "H1")]],
        reviews=[verdict(want())],
    )
    assert (found.status, found.hadith) == ("answered", [SECOND])


def test_a_follow_up_for_a_source_the_caller_excluded_is_not_run():
    found, agent, *_ = ask(sources=[SourceType.QURAN], reviews=[verdict(want("hadith"))])
    assert (found.review.followups, found.review.enough) == ([], True)
    assert agent.sent["H"] == []


def test_the_reviewer_is_not_called_after_a_ruling_or_when_it_is_turned_off():
    found, agent, *_ = ask(quran=[[submit("ruling_requested")]], reviews=[])
    assert (found.status, found.review, agent.reviewed) == ("ruling_requested", None, [])
    found, agent, *_ = ask(reviews=[verdict()], settings={"review_enabled": False})
    assert (found.review, agent.reviewed) == (None, [])
    found, agent, *_ = ask(reviews=[verdict()], settings={"review_max_rounds": 0})
    assert (found.review, agent.reviewed) == (None, [])


def test_a_reviewer_that_fails_leaves_the_first_round_standing():
    found, *_ = ask(reviews=["oops", "oops"])
    assert (found.status, found.ayat, found.hadith) == ("answered", [AYAH], [HADITH])
    assert (found.review.failed, found.review.enough, found.review.followups) == (True, False, [])
    assert found.review.tokens == 10


def test_each_round_is_reviewed_again_until_the_limit():
    found, agent, *_ = ask(
        hadith=[[submit("answered", "H1")]] + [[submit("insufficient_evidence")]] * 2,
        reviews=[verdict(want(query="أ")), verdict(want(query="ب"))],
        settings={"review_max_rounds": 2},
    )
    assert [f.query for f in found.review.followups] == ["أ", "ب"]
    assert found.review.rounds == 2
    assert len(agent.reviewed) == 2
    # The second review is told what was searched, so it does not repeat it.
    assert "hadith: q | أ" in agent.reviewed[1][1]["content"].replace("q |", "q |")


# Effort levels


def tools_offered(agent, who="A") -> list[str]:
    return agent.sent[who][0][1]


def test_the_medium_preset_is_what_every_setting_defaults_to():
    defaults = Settings(_env_file=None)
    assert defaults.effort == Effort.MEDIUM
    assert {name: getattr(defaults, name) for name in PRESETS[Effort.MEDIUM]} == PRESETS[
        Effort.MEDIUM
    ]
    for level in (Effort.LOW, Effort.HIGH):
        assert PRESETS[level].keys() == PRESETS[Effort.MEDIUM].keys()
    assert PRESETS[Effort.MINIMAL].keys() <= PRESETS[Effort.MEDIUM].keys()


def test_a_level_fills_in_only_what_was_not_set():
    settings = Settings(_env_file=None, max_tool_calls=9)
    low, high = settings.at(Effort.LOW), settings.at(Effort.HIGH)
    assert (low.max_tool_calls, low.review_enabled, low.effort) == (9, False, Effort.LOW)
    assert (high.max_tool_calls, high.search_top_k, high.effort) == (9, 10, Effort.HIGH)
    assert (settings.max_tool_calls, settings.search_top_k, settings.effort) == (
        9,
        5,
        Effort.MEDIUM,
    )


def test_the_configured_level_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("SANAD_EFFORT", "low")
    settings = Settings(_env_file=None)
    assert (settings.effort, settings.resolved().max_tool_calls) == (Effort.LOW, 0)


def test_a_level_may_be_named_and_an_unknown_name_is_refused():
    assert Settings(_env_file=None).at("high").effort is Effort.HIGH
    with pytest.raises(ValueError):
        Settings(_env_file=None).at("extreme")


def test_the_answer_says_which_level_ran_and_medium_is_the_default():
    found, _, _, planned = ask()
    assert (found.effort, len(planned)) == (Effort.MEDIUM, 1)
    found, *_ = ask(effort="high")
    assert found.effort == Effort.HIGH


def test_low_has_no_planner_call_no_tools_and_no_reviewer():
    found, agent, _, planned = ask(effort="low", reviews=[verdict(want())])
    assert (found.status, found.effort) == ("answered", Effort.LOW)
    assert planned == [] and agent.reviewed == [] and found.review is None
    assert tools_offered(agent) == ["submit"] and tools_offered(agent, "H") == ["submit"]
    assert found.plan == {"quran": ["q"], "hadith": ["q"]}


def test_medium_offers_the_tools_and_high_allows_a_second_review_round():
    _, agent, *_ = ask()
    assert len(tools_offered(agent)) > 1
    found, agent, *_ = ask(
        hadith=[[submit("answered", "H1")]] + [[submit("insufficient_evidence")]] * 2,
        reviews=[verdict(want(query="أ")), verdict(want(query="ب"))],
        effort="high",
    )
    assert (found.review.rounds, len(agent.reviewed)) == (2, 2)


def test_high_searches_ten_results_and_a_top_k_of_your_own_still_wins():
    for effort, top_k, expected in [("high", None, 10), ("medium", None, 5), ("high", 3, 3)]:
        _, _, searcher, _ = ask(effort=effort, **({"top_k": top_k} if top_k else {}))
        assert {filters["top_k"] for *_, filters in searcher.searched} == {expected}


def test_a_setting_of_your_own_beats_the_level():
    _, agent, *_ = ask(effort="low", settings={"max_tool_calls": 2})
    assert len(tools_offered(agent)) > 1


def test_a_lookup_ran_no_level_and_a_refusal_ran_only_the_router():
    found, *_ = ask(searcher=FakeSearcher(mode=SearchMode.REFERENCE))
    assert found.effort is None
    found, agent, _, planned = ask(route="personal_ruling", effort="high")
    assert (found.effort, planned, agent.sent) == (Effort.HIGH, [], {"A": [], "H": []})


def minimal(**kwargs):
    # Empty scripts: a researcher that was called anyway would fail.
    return ask(quran=[], hadith=[], effort="minimal", **kwargs)


def test_minimal_calls_the_router_and_no_chat_model():
    found, agent, searcher, planned = minimal(reviews=[])
    assert (planned, agent.sent, agent.reviewed) == ([], {"A": [], "H": []}, [])
    assert (found.route, found.router_tokens) == (Route.SEARCH, 7)
    assert (found.status, found.ayat, found.hadith) == ("answered", [AYAH], [HADITH])
    assert (found.model, found.prompt_tokens, found.turns, found.review) == (None, 0, 0, None)
    assert found.effort == Effort.MINIMAL
    assert [(query, sources) for query, sources, _ in searcher.searched] == [
        ("q", ("quran",)),
        ("q", ("hadith",)),
    ]


def test_minimal_says_its_results_were_not_reviewed():
    found, *_ = minimal()
    assert found.message == prompts.UNREVIEWED_NOTE
    found, *_ = minimal(route="general_ruling")
    assert found.message == f"{prompts.UNREVIEWED_NOTE} {prompts.GENERAL_RULING_NOTE}"


def test_minimal_keeps_the_grade_order_and_one_record_per_narration():
    hasan = HADITH.model_copy(update={"grade": "حسن"})
    sahih = SECOND.model_copy(update={"grade": "صحيح"})
    found, *_ = minimal(searcher=FakeSearcher(hadith=(hasan, sahih)))
    assert found.hadith == [sahih, hasan]
    twin = hasan.model_copy(update={"id": 3, "grade": "صحيح"})
    found, *_ = minimal(searcher=FakeSearcher(hadith=(hasan, twin)))
    assert found.hadith == [twin]
    assert found.retrieved == [AYAH, hasan, twin]


def test_minimal_searches_only_the_allowed_sources_with_the_callers_filters():
    found, _, searcher, _ = minimal(sources=[SourceType.HADITH], grades=["صحيح"], top_k=3)
    assert (found.ayat, found.hadith) == ([], [HADITH])
    [(_, sources, filters)] = searcher.searched
    assert sources == ("hadith",)
    assert (filters["grades"], filters["top_k"]) == (["صحيح"], 3)


def test_minimal_with_nothing_found_is_insufficient():
    found, *_ = minimal(searcher=FakeSearcher(ayat=(), hadith=()))
    assert (found.status, found.message) == (
        "insufficient_evidence",
        prompts.INSUFFICIENT_MESSAGE,
    )


def test_minimal_refuses_what_the_router_refuses():
    found, _, searcher, _ = minimal(route="personal_ruling")
    assert (found.status, found.message) == ("ruling_requested", prompts.RULING_MESSAGE)
    assert searcher.searched == [] and found.retrieved == []

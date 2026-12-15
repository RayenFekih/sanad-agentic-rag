"""The serving layers, with fake models and searches: no services, no API calls."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from mcp.client import Client
from opensearchpy import ConnectionError as SearchDown
from test_answer import AYAH, HADITH, FakeAgent, FakeSearcher, submit

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.answerer import Answerer
from sanad_agentic_rag.graph.model import Reply, ToolCall, Turn, Verdict
from sanad_agentic_rag.serve.api import create_app
from sanad_agentic_rag.serve.mcp_server import build_server


class ServedSearcher(FakeSearcher):
    """Also the lookups the server offers."""

    def search(self, query, sources=None, **filters):
        if query == "down":
            raise SearchDown("N/A", "refused", Exception("at http://user:secret@host"))
        return super().search(query, sources or ["quran", "hadith"], **filters)

    def lookup(self, query, sources=None, **filters):
        if query == "2:1":
            return self._found(None, self.ayat, [])
        if ":" in query:
            raise ValueError(f"no such ayah: {query}")
        return None

    def get_hadith(self, hadith_id):
        if hadith_id != HADITH.id:
            raise ValueError(f"no such hadith: {hadith_id}")
        return HADITH


def call(tool: str, arguments: dict, *, route: str = "search", limits=None):
    """One tool call through a real MCP client, in memory."""
    searcher = ServedSearcher()
    agent = FakeAgent([[submit("answered", "A1")]], [[submit("answered", "H1")]])

    def router(model, state, question):
        return Verdict(choice=route, probabilities={route: 0.9}, confidence=0.9)

    def chat(model, messages, response_format):
        return Reply(content="{}")

    settings = Settings(_env_file=None, review_enabled=False)

    async def run():
        with Answerer(
            settings, searcher=searcher, router=router, chat=chat, agent=agent
        ) as answerer:
            async with Client(build_server(answerer, searcher, limits)) as client:
                return await client.call_tool(tool, arguments), await client.list_tools()

    result, listed = asyncio.run(run())
    return result, searcher, listed


def test_the_server_offers_four_tools_and_says_which_are_not_routed():
    *_, listed = call("get_hadith", {"hadith_id": 1})
    tools = {t.name: t.description for t in listed.tools}
    assert set(tools) == {"ask", "search", "get_ayah", "get_hadith"}
    assert "no safety routing" in tools["search"]


def test_ask_returns_records_as_stored_and_nothing_a_model_wrote():
    result, *_ = call("ask", {"question": "q"})
    got = result.structured_content
    assert (got["status"], got["effort"]) == ("answered", "medium")
    assert got["ayat"][0]["ayat"][0]["uthmani"] == AYAH.ayat[0].uthmani
    assert got["hadith"][0]["text"] == HADITH.text
    assert got["hadith"][0]["grade"] is None
    assert got["attributions"] == ["a (version 1)"]
    assert not {"plan", "tool_calls", "review", "retrieved"} & set(got)


def test_ask_refuses_what_the_router_refuses():
    result, searcher, _ = call("ask", {"question": "q"}, route="personal_ruling")
    got = result.structured_content
    assert (got["status"], got["message"]) == ("ruling_requested", prompts.RULING_MESSAGE)
    assert (got["ayat"], got["hadith"], searcher.searched) == ([], [], [])


def test_ask_takes_an_effort_and_a_source():
    result, searcher, _ = call("ask", {"question": "q", "effort": "minimal", "source": "hadith"})
    assert result.structured_content["effort"] == "minimal"
    assert [sources for _, sources, _ in searcher.searched] == [("hadith",)]


def test_search_and_the_lookups_return_records():
    result, searcher, _ = call("search", {"query": "q", "top_k": 3})
    assert result.structured_content["hadith"][0]["id"] == 1
    assert searcher.searched[0][2]["top_k"] == 3
    result, *_ = call("get_ayah", {"sura": 2, "aya": 1})
    assert len(result.structured_content["ayat"]) == 1
    result, *_ = call("get_hadith", {"hadith_id": 1})
    assert result.structured_content["hadith"][0]["title"] == HADITH.title


@pytest.mark.parametrize(
    ("tool", "arguments", "said"),
    [
        ("get_hadith", {"hadith_id": 9}, "no such hadith: 9"),
        ("get_ayah", {"sura": 2, "aya": 999}, "no such ayah"),
        ("search", {"query": "down"}, "is OpenSearch running"),
        ("search", {"query": ""}, "validation error"),
        ("ask", {"question": "x" * 2001}, "validation error"),
    ],
)
def test_a_failure_is_explained_without_internals(tool, arguments, said):
    result, *_ = call(tool, arguments)
    text = json.dumps([c.text for c in result.content])
    assert result.is_error and said in text
    assert "secret" not in text and "Traceback" not in text


# REST API


def client(route: str = "search", searcher=None, quran=None, hadith=None, router=None, **given):
    searcher = searcher or ServedSearcher()
    quran = quran if quran is not None else [[submit("answered", "A1")]] * 8
    hadith = hadith if hadith is not None else [[submit("answered", "H1")]] * 8

    def agent(model, messages, tools):
        who = "A" if messages[0]["content"].startswith(prompts.QURAN_SYSTEM) else "H"
        # A researcher's turn is told by how far its own conversation has gone.
        turn = sum(m["role"] == "assistant" for m in messages)
        calls = (quran if who == "A" else hadith)[turn]
        return Turn(calls=calls, prompt_tokens=10, completion_tokens=2)

    def own_router(model, state, question):
        return Verdict(choice=route, probabilities={route: 0.9}, confidence=0.9)

    router = router or own_router

    def chat(model, messages, response_format):
        return Reply(content="{}")

    settings = Settings(
        _env_file=None,
        review_enabled=False,
        **({"max_concurrent_runs": 20, "rate_limit_per_minute": 1000} | given),
    )
    answerer = Answerer(settings, searcher=searcher, router=router, chat=chat, agent=agent)
    return TestClient(create_app(answerer, searcher, hosts=["testserver"], settings=settings))


def events(response) -> list[tuple[str, dict]]:
    found = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        found.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return found


def test_ask_answers_and_keeps_the_trace_apart():
    got = client().post("/api/ask", json={"question": "q"}).json()
    assert (got["status"], got["effort"]) == ("answered", "medium")
    assert got["hadith"][0]["text"] == HADITH.text
    assert got["trace"]["plan"] == {"quran": ["q"], "hadith": ["q"]}
    assert got["trace"]["route"] == "search" and "seconds" in got
    assert not {"plan", "tool_calls", "review"} & set(got)


def test_the_stream_shows_the_steps_and_ends_with_the_answer():
    search = ToolCall(id="s", name="search_hadith", arguments='{"query": "المزيد"}')
    served = client(hadith=[[search], [submit("answered", "H1")]])
    found = events(served.post("/api/ask/stream", json={"question": "q"}))
    steps = [data for name, data in found if name == "step"]
    names = [step["step"] for step in steps]
    assert names[:2] == ["route", "plan"]
    assert sorted(names[2:]) == [
        "research",
        "research",
        "research_started",
        "research_started",
        "tool",
    ]
    [tool] = [step for step in steps if step["step"] == "tool"]
    assert (tool["source"], tool["name"]) == ("hadith", "search_hadith")
    # No source text travels before the answer.
    assert HADITH.text not in json.dumps(steps, ensure_ascii=False)
    name, answer = found[-1]
    assert (name, answer["status"]) == ("answer", "answered")
    assert [t["name"] for t in answer["trace"]["tool_calls"]] == ["search_hadith"]


def test_a_refusal_and_a_failure_are_both_streamed_as_an_ending():
    found = events(client("personal_ruling").post("/api/ask/stream", json={"question": "q"}))
    assert [name for name, _ in found] == ["step", "answer"]
    assert found[-1][1]["status"] == "ruling_requested"
    served = client()
    found = events(served.post("/api/ask/stream", json={"question": "down"}))
    name, data = found[-1]
    assert (name, data["message"].endswith("is OpenSearch running?")) == ("error", True)
    assert "secret" not in json.dumps(found)


def test_search_and_the_lookups():
    served = client()
    assert served.get("/api/search", params={"query": "q"}).json()["hadith"][0]["id"] == 1
    assert served.get("/api/ayah/2/1").json()["ayat"]
    assert served.get("/api/hadith/1").json()["hadith"][0]["title"] == HADITH.title


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/api/hadith/9", 404),
        ("/api/ayah/2/999", 404),
        ("/api/search?query=down", 503),
        ("/api/search?query=", 422),
    ],
)
def test_a_failed_request_has_its_status_and_no_internals(path, status):
    response = client().get(path)
    assert response.status_code == status
    assert "secret" not in response.text and "Traceback" not in response.text


def test_requests_from_other_sites_and_host_names_are_refused():
    served = client()
    body = {"question": "q"}
    for headers in ({"origin": "http://elsewhere.example"}, {"sec-fetch-site": "cross-site"}):
        assert served.post("/api/ask", json=body, headers=headers).status_code == 403
    assert served.get("/api/health", headers={"host": "elsewhere.example"}).status_code == 400
    same = {"origin": "http://testserver", "sec-fetch-site": "same-origin"}
    assert served.post("/api/ask", json=body, headers=same).status_code == 200
    # A form on another page can only send plain types, which are not read as a question.
    plain = served.post(
        "/api/ask", content='{"question": "q"}', headers={"content-type": "text/plain"}
    )
    assert plain.status_code == 422
    assert served.post("/api/ask", json={"question": "x" * 2001}).status_code == 422
    assert served.post("/api/ask", json=body | {"model": "other"}).status_code == 422


def test_questions_asked_at_once_are_each_answered():
    served = client()
    with ThreadPoolExecutor(6) as pool:
        replies = list(
            pool.map(lambda _: served.post("/api/ask", json={"question": "q"}), range(6))
        )
    assert [r.json()["status"] for r in replies] == ["answered"] * 6


def test_the_demo_page_loads_nothing_from_elsewhere_and_reads_no_text_as_html():
    response = client().get("/")
    assert response.status_code == 200
    assert response.headers["content-security-policy"].startswith("default-src 'none'")
    page = response.text
    for forbidden in ("http://", "https://", "innerHTML", "outerHTML", "insertAdjacentHTML"):
        assert forbidden not in page


def test_the_demo_page_gets_its_quran_font_from_this_server():
    api = client()
    page = api.get("/")
    assert 'url("/fonts/SanadQuran.woff2")' in page.text
    assert "font-src 'self'" in page.headers["content-security-policy"]
    font = api.get("/fonts/SanadQuran.woff2")
    assert font.headers["content-type"] == "font/woff2"
    assert font.content.startswith(b"wOF2")

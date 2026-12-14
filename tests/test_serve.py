"""The serving layers, with fake models and searches: no services, no API calls."""

import asyncio
import json

import pytest
from mcp.client import Client
from opensearchpy import ConnectionError as SearchDown
from test_answer import AYAH, HADITH, FakeAgent, FakeSearcher, submit

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.answerer import Answerer
from sanad_agentic_rag.graph.model import Reply, Verdict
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


def call(tool: str, arguments: dict, *, route: str = "search"):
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
            async with Client(build_server(answerer, searcher)) as client:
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

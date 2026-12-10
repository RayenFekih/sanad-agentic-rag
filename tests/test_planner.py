"""A fake model: no services, no API calls."""

import json

import pytest

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph.model import Reply, ToolCall, Turn, probe_tools
from sanad_agentic_rag.graph.research import make_plan
from sanad_agentic_rag.models import SourceType

BOTH = [SourceType.QURAN, SourceType.HADITH]


def plan(content: str, query: str = " سؤال ", sources=BOTH, limit: int = 3):
    sent: list[list[dict]] = []

    def chat(model, messages, response_format):
        sent.append(messages)
        return Reply(content=content)

    settings = Settings(_env_file=None, plan_max_queries=limit)
    found, _ = make_plan(chat, settings, query, sources)
    return found, sent


def reply(quran=(), hadith=()) -> str:
    return json.dumps({"quran": list(quran), "hadith": list(hadith)})


def test_the_question_comes_first_then_each_sources_queries():
    found, sent = plan(reply(["ذهب الولد"], ["قرأ الطالب", "كتب الدرس"]))
    assert found == {"quran": ["سؤال", "ذهب الولد"], "hadith": ["سؤال", "قرأ الطالب", "كتب الدرس"]}
    assert sent[0][1] == {"role": "user", "content": "سؤال"}


def test_empty_and_repeated_queries_are_dropped_and_the_rest_trimmed():
    queries = [" ", "سُؤال", "ذَهَبَ الولد", "ذهب  الولد", "قرأ", "كتب"]
    found, _ = plan(reply(queries, queries), limit=3)
    assert found["quran"] == ["سؤال", "ذَهَبَ الولد", "قرأ"]


@pytest.mark.parametrize("bad", ["", "not json", json.dumps({"quran": "قرأ"})])
def test_a_reply_that_is_not_a_plan_searches_the_question(bad):
    found, _ = plan(bad)
    assert found == {"quran": ["سؤال"], "hadith": ["سؤال"]}


def test_only_the_requested_sources_are_planned():
    found, _ = plan(reply(["قرأ"], ["كتب"]), sources=[SourceType.HADITH])
    assert found == {"hadith": ["سؤال", "كتب"]}


@pytest.mark.parametrize(("query", "limit"), [("«ذهب الولد»", 3), ("سؤال", 1)])
def test_no_model_when_there_is_nothing_to_plan(query, limit):
    found, sent = plan("", query=query, limit=limit)
    assert (found, sent) == ({"quran": [query], "hadith": [query]}, [])


def agent(*turns: Turn):
    sent: list[list[dict]] = []

    def chat(model, messages, tools):
        sent.append(list(messages))
        return turns[len(sent) - 1]

    return chat, sent


def call(name: str, **arguments: str) -> Turn:
    return Turn(calls=[ToolCall(id=name, name=name, arguments=json.dumps(arguments))])


def test_the_tool_probe_feeds_the_result_back():
    chat, sent = agent(call("get_word"), call("submit", word="قلم"))
    probe_tools(chat, "m")
    assert [m["role"] for m in sent[1]] == ["user", "assistant", "tool"]


@pytest.mark.parametrize(
    "turns", [[Turn()], [call("get_word"), Turn()], [call("get_word"), call("submit", word="x")]]
)
def test_the_tool_probe_rejects_a_model_that_does_not_follow(turns):
    chat, _ = agent(*turns)
    with pytest.raises(ValueError):
        probe_tools(chat, "m")

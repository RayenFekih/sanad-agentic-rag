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


def test_each_source_gets_its_own_queries():
    found, sent = plan(reply(["ذهب الولد"], ["قرأ الطالب", "كتب الدرس"]))
    assert found == {"quran": ["ذهب الولد"], "hadith": ["قرأ الطالب", "كتب الدرس"]}
    assert sent[0][1] == {"role": "user", "content": "سؤال"}


def test_empty_and_repeated_queries_are_dropped_and_the_rest_trimmed():
    queries = [" ", "ذَهَبَ الولد", "ذهب  الولد", "قرأ", "كتب"]
    found, _ = plan(reply(queries, queries), limit=2)
    assert found["quran"] == ["ذَهَبَ الولد", "قرأ"]


@pytest.mark.parametrize("bad", ["", "not json", json.dumps({"quran": "قرأ"})])
def test_a_reply_that_is_not_a_plan_searches_the_question(bad):
    found, _ = plan(bad)
    assert found == {"quran": ["سؤال"], "hadith": ["سؤال"]}


def test_a_source_without_queries_still_searches_the_question():
    found, _ = plan(reply(quran=["قرأ"]))
    assert found == {"quran": ["قرأ"], "hadith": ["سؤال"]}


def test_only_the_requested_sources_are_planned():
    found, _ = plan(reply(["قرأ"], ["كتب"]), sources=[SourceType.HADITH])
    assert found == {"hadith": ["كتب"]}


def test_a_quoted_phrase_is_kept_as_typed_without_a_model():
    found, sent = plan("", query="«ذهب الولد»")
    assert (found, sent) == ({"quran": ["«ذهب الولد»"], "hadith": ["«ذهب الولد»"]}, [])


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

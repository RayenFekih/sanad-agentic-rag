"""The chat call and the shape of what comes back. Any OpenAI-compatible Chat Completions API."""

import json
from collections.abc import Callable

import httpx
from openai import OpenAI

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.models import FollowUp, Record, SourceType, UpstreamError


class Reply(Record):
    content: str
    """Empty when the model refused or was cut off, so that it fails validation."""
    prompt_tokens: int = 0
    completion_tokens: int = 0


Chat = Callable[[str, list[dict], dict], Reply]
"""Model, messages and `response_format`, to a reply."""


class ToolCall(Record):
    id: str
    name: str
    arguments: str
    """As the model wrote them: JSON that still has to be checked."""


class Turn(Record):
    """One turn of an agent: the tools it wants run. Any prose it wrote is dropped."""

    calls: list[ToolCall] = []
    """Empty when the model refused, was cut off or only wrote text."""
    prompt_tokens: int = 0
    completion_tokens: int = 0


ToolChat = Callable[[str, list[dict], list[dict]], Turn]
"""Model, messages and tools, to a turn. The model has to call a tool."""


def tool(name: str, description: str, properties: dict) -> dict:
    """A strict function tool. Every property is required."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            },
        },
    }


def assistant_message(turn: Turn) -> dict:
    """The turn as it goes back into the conversation, before the tools' results."""
    return {
        "role": "assistant",
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": call.arguments},
            }
            for call in turn.calls
        ],
    }


def tool_message(call: ToolCall, content: str) -> dict:
    return {"role": "tool", "tool_call_id": call.id, "content": content}


class Selection(Record):
    status: str
    selected: list[str]


class Plan(Record):
    """Search queries per source. They are searched, never shown."""

    quran: list[str] = []
    hadith: list[str] = []


def plan_format() -> dict:
    """A strict JSON schema. How many queries are kept is decided in code."""
    queries = {"type": "array", "items": {"type": "string"}}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "plan",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {"quran": queries, "hadith": queries},
                "required": ["quran", "hadith"],
                "additionalProperties": False,
            },
        },
    }


class ReviewReply(Record):
    """What the reviewer returns: enough, or the searches it wants. Code checks them."""

    enough: bool
    followups: list[FollowUp]


def review_format() -> dict:
    """A strict JSON schema. How many follow-ups are kept is decided in code."""
    followup = {
        "type": "object",
        "properties": {
            "source": {"type": "string", "enum": [source.value for source in SourceType]},
            "query": {"type": "string"},
            "reason": {"type": "string"},
        },
        "required": ["source", "query", "reason"],
        "additionalProperties": False,
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "review",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "enough": {"type": "boolean"},
                    "followups": {"type": "array", "items": followup},
                },
                "required": ["enough", "followups"],
                "additionalProperties": False,
            },
        },
    }


def openai_chat(base_url: str, api_key: str, timeout: float = 60, max_tokens: int = 8000) -> Chat:
    client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout)

    def chat(model: str, messages: list[dict], response_format: dict) -> Reply:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            response_format=response_format,
            max_completion_tokens=max_tokens,
        )
        choice = response.choices[0]
        usage = response.usage
        complete = choice.finish_reason == "stop"
        return Reply(
            content=(choice.message.content or "") if complete else "",
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )

    return chat


def openai_tool_chat(
    base_url: str, api_key: str, timeout: float = 60, max_tokens: int = 8000
) -> ToolChat:
    client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout)

    def chat(model: str, messages: list[dict], tools: list[dict]) -> Turn:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="required",
            max_completion_tokens=max_tokens,
        )
        choice = response.choices[0]
        usage = response.usage
        # A cut-off call has half its arguments, so nothing of it is used.
        complete = choice.finish_reason not in ("length", "content_filter")
        calls = (choice.message.tool_calls or []) if complete else []
        return Turn(
            calls=[
                ToolCall(id=c.id, name=c.function.name, arguments=c.function.arguments)
                for c in calls
                if c.type == "function"
            ],
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )

    return chat


class Verdict(Record):
    """Jev's answer to one choice question."""

    choice: str
    probabilities: dict[str, float]
    confidence: float
    input_tokens: int = 0


Router = Callable[[str, str, dict], Verdict]
"""Model, the text to judge and a `choice` question, to a verdict."""


def jev_router(base_url: str, api_key: str) -> Router:
    """A TypeSafe System One API. It answers a typed question and cannot write text."""
    url = f"{base_url.rstrip('/')}/systemone"
    headers = {"Authorization": f"Bearer {api_key}"}

    def route(model: str, state: str, question: dict) -> Verdict:
        body = {"model": model, "state": state, "questions": {"route": question}}
        response = httpx.post(url, json=body, headers=headers, timeout=30)
        if response.status_code != 200:
            raise UpstreamError(
                f"router API answered {response.status_code}: {response.text[:300]}",
                f"the router API answered {response.status_code}",
            )
        data = response.json()
        try:
            answer = data["answers"]["route"]
            return Verdict(
                choice=answer["choice"],
                probabilities=answer["probabilities"],
                confidence=answer["confidence"],
                input_tokens=(data.get("usage") or {}).get("input_tokens", 0),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise UpstreamError(
                f"unexpected reply from {url}: {response.text[:300]}",
                "the router API sent a reply that was not understood",
            ) from error

    return route


def settings_router(settings: Settings) -> Router:
    """The configured router API. The key is only needed once the router is called."""
    built: list[Router] = []

    def route(model: str, state: str, question: dict) -> Verdict:
        if not built:
            key = settings.router_api_key
            if not key:
                raise UpstreamError(
                    "SANAD_ROUTER_API_KEY is not set", "the router API is not set up"
                )
            built.append(jev_router(settings.router_base_url, key.get_secret_value()))
        return built[0](model, state, question)

    return route


def settings_chat(settings: Settings) -> Chat:
    """The configured chat API. The key is only needed once a model is actually called."""
    built: list[Chat] = []

    def chat(model: str, messages: list[dict], response_format: dict) -> Reply:
        if not built:
            key = settings.chat_api_key
            if not key:
                raise UpstreamError("SANAD_CHAT_API_KEY is not set", "the chat API is not set up")
            built.append(
                openai_chat(
                    settings.chat_base_url,
                    key.get_secret_value(),
                    settings.chat_timeout,
                    settings.chat_max_output_tokens,
                )
            )
        return built[0](model, messages, response_format)

    return chat


def settings_tool_chat(settings: Settings) -> ToolChat:
    """As `settings_chat`, for the agents."""
    built: list[ToolChat] = []

    def chat(model: str, messages: list[dict], tools: list[dict]) -> Turn:
        if not built:
            key = settings.chat_api_key
            if not key:
                raise UpstreamError("SANAD_CHAT_API_KEY is not set", "the chat API is not set up")
            built.append(
                openai_tool_chat(
                    settings.chat_base_url,
                    key.get_secret_value(),
                    settings.chat_timeout,
                    settings.chat_max_output_tokens,
                )
            )
        return built[0](model, messages, tools)

    return chat


def probe(chat: Chat, model: str) -> None:
    """One tiny call. Raises if the reply does not fit the schema."""
    messages = [{"role": "user", "content": prompts.PROBE}]
    reply = chat(model, messages, plan_format())
    Plan.model_validate_json(reply.content)


def probe_tools(chat: ToolChat, model: str) -> None:
    """A tiny round trip: call a tool, read its result, submit it. Raises if a step fails."""
    tools = [
        tool("get_word", prompts.TOOL_PROBE_GET, {}),
        tool("submit", prompts.TOOL_PROBE_SUBMIT, {"word": {"type": "string"}}),
    ]
    messages = [{"role": "user", "content": prompts.TOOL_PROBE}]
    first = chat(model, messages, tools)
    if not first.calls or first.calls[0].name != "get_word":
        raise ValueError("the model did not call the tool it was asked to call")
    messages.append(assistant_message(first))
    messages += [tool_message(call, prompts.TOOL_PROBE_WORD) for call in first.calls]
    second = chat(model, messages, tools)
    if not second.calls or second.calls[0].name != "submit":
        raise ValueError("the model did not submit after reading the tool's result")
    if json.loads(second.calls[0].arguments).get("word") != prompts.TOOL_PROBE_WORD:
        raise ValueError("the model did not pass on the tool's result")


def probe_router(router: Router, model: str) -> Verdict:
    """One tiny call. Raises if the reply is not a choice among the options sent."""
    question = prompts.ROUTER_PROBE_QUESTION
    verdict = router(model, prompts.ROUTER_PROBE_STATE, question)
    if verdict.choice not in question["criteria"]:
        raise ValueError(f"the router chose {verdict.choice!r}, which was not offered")
    return verdict

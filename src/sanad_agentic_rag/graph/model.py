"""The chat call and the shape of what comes back. Any OpenAI-compatible Chat Completions API."""

from collections.abc import Callable

import httpx
from openai import OpenAI

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.models import Record


class Reply(Record):
    content: str
    """Empty when the model refused or was cut off, so that it fails validation."""
    prompt_tokens: int = 0
    completion_tokens: int = 0


Chat = Callable[[str, list[dict], dict], Reply]
"""Model, messages and `response_format`, to a reply."""


class Selection(Record):
    status: str
    selected: list[str]


def selection_format(labels: list[str]) -> dict:
    """A strict JSON schema. The labels on offer are listed, and checked again in code."""
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "selection",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "enum": ["answered", "insufficient_evidence", "ruling_requested"],
                    },
                    "selected": {"type": "array", "items": {"type": "string", "enum": labels}},
                },
                "required": ["status", "selected"],
                "additionalProperties": False,
            },
        },
    }


def openai_chat(base_url: str, api_key: str) -> Chat:
    client = OpenAI(base_url=base_url, api_key=api_key)

    def chat(model: str, messages: list[dict], response_format: dict) -> Reply:
        response = client.chat.completions.create(
            model=model, messages=messages, response_format=response_format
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
            raise ValueError(f"router API answered {response.status_code}: {response.text[:300]}")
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
            raise ValueError(f"unexpected reply from {url}: {response.text[:300]}") from error

    return route


def settings_router(settings: Settings) -> Router:
    """The configured router API. The key is only needed once the router is called."""
    built: list[Router] = []

    def route(model: str, state: str, question: dict) -> Verdict:
        if not built:
            key = settings.router_api_key
            if not key:
                raise ValueError("SANAD_ROUTER_API_KEY is not set")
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
                raise ValueError("SANAD_CHAT_API_KEY is not set")
            built.append(openai_chat(settings.chat_base_url, key.get_secret_value()))
        return built[0](model, messages, response_format)

    return chat


def probe(chat: Chat, model: str) -> None:
    """One tiny call. Raises if the reply does not fit the schema."""
    messages = [{"role": "user", "content": prompts.PROBE}]
    reply = chat(model, messages, selection_format(["A1"]))
    Selection.model_validate_json(reply.content)


def probe_router(router: Router, model: str) -> Verdict:
    """One tiny call. Raises if the reply is not a choice among the options sent."""
    question = prompts.ROUTER_PROBE_QUESTION
    verdict = router(model, prompts.ROUTER_PROBE_STATE, question)
    if verdict.choice not in question["criteria"]:
        raise ValueError(f"the router chose {verdict.choice!r}, which was not offered")
    return verdict

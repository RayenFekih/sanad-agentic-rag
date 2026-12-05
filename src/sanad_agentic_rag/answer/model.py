"""The chat call and the shape of what comes back. Any OpenAI-compatible Chat Completions API."""

from collections.abc import Callable

from openai import OpenAI

from sanad_agentic_rag.answer import prompts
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


def probe(chat: Chat, model: str) -> None:
    """One tiny call. Raises if the reply does not fit the schema."""
    messages = [{"role": "user", "content": prompts.PROBE}]
    reply = chat(model, messages, selection_format(["A1"]))
    Selection.model_validate_json(reply.content)

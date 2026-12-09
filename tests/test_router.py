"""The Jev call against a fake HTTP reply: no network."""

import httpx
import pytest

from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.model import Verdict, jev_router, probe_router

URL = "https://router.example/v1/systemone"
GOOD = {
    "model": "jev-1.14.0",
    "answers": {
        "route": {
            "type": "choice",
            "choice": "greeting",
            "probabilities": {"greeting": 0.9, "other": 0.1},
            "confidence": 0.8,
        }
    },
    "usage": {"input_tokens": 12, "output_tokens": 0},
}


def fake_post(monkeypatch, body, status=200):
    sent = {}

    def post(url, json, headers, timeout):
        sent.update(url=url, json=json, headers=headers)
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    return sent


def test_the_question_is_sent_and_the_verdict_read(monkeypatch):
    sent = fake_post(monkeypatch, GOOD)
    verdict = jev_router("https://router.example/v1/", "key")("jev", "نص", {"type": "choice"})
    assert sent["url"] == URL
    assert sent["headers"] == {"Authorization": "Bearer key"}
    assert sent["json"] == {
        "model": "jev",
        "state": "نص",
        "questions": {"route": {"type": "choice"}},
    }
    assert verdict == Verdict(
        choice="greeting",
        probabilities={"greeting": 0.9, "other": 0.1},
        confidence=0.8,
        input_tokens=12,
    )


def test_an_unexpected_reply_is_an_error_that_shows_it(monkeypatch):
    fake_post(monkeypatch, {"result": "ok"})
    with pytest.raises(ValueError, match="unexpected reply"):
        jev_router("https://router.example/v1", "key")("jev", "نص", {})


def test_an_error_reply_is_raised_with_the_providers_message(monkeypatch):
    fake_post(monkeypatch, {"error": {"message": "bad key", "code": "invalid_api_key"}}, 401)
    with pytest.raises(ValueError, match="401.*bad key"):
        jev_router("https://router.example/v1", "key")("jev", "نص", {})


def test_the_probe_rejects_a_choice_that_was_not_offered():
    def router(model, state, question):
        return Verdict(choice="fatwa", probabilities={}, confidence=1)

    with pytest.raises(ValueError, match="not offered"):
        probe_router(router, "jev")


def test_the_probe_question_is_arabic_with_named_options():
    assert set(prompts.ROUTER_PROBE_QUESTION["criteria"]) == {"greeting", "other"}

"""Keys, rate limits, caps and what a failure may say. Fakes only: nothing is called."""

import asyncio
import json
import threading
import time

import pytest
from test_serve import call, client

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.models import Answer, AnswerStatus, Review, UpstreamError
from sanad_agentic_rag.serve import api
from sanad_agentic_rag.serve.limits import Limits, Refused, tokens_spent
from sanad_agentic_rag.serve.views import explain

KEY = "k" * 24
ASK = {"question": "ما أجمل الجو اليوم"}


def settings(tmp_path=None, **given) -> Settings:
    path = {"usage_path": tmp_path / "usage.db"} if tmp_path else {}
    return Settings(_env_file=None, **path, **given)


def test_no_key_set_means_open():
    assert client().post("/api/ask", json=ASK).status_code == 200


def test_a_key_is_required_on_every_api_call_but_the_page_is_open():
    served = client(api_key=KEY)
    assert served.post("/api/ask", json=ASK).status_code == 401
    assert served.get("/api/search", params={"query": "q"}).status_code == 401
    bad = served.post("/api/ask", json=ASK, headers={"authorization": "Bearer wrong"})
    assert bad.status_code == 401 and bad.headers["www-authenticate"] == "Bearer"
    assert "wrong" not in bad.text
    assert served.get("/").status_code == 200


def test_the_right_key_is_let_in_for_both_ways_of_asking():
    served = client(api_key=KEY)
    headers = {"authorization": f"Bearer {KEY}"}
    assert served.post("/api/ask", json=ASK, headers=headers).status_code == 200
    streamed = served.post("/api/ask/stream", json=ASK, headers=headers)
    assert streamed.status_code == 200 and "event: answer" in streamed.text


def test_calls_past_the_rate_limit_are_turned_away():
    served = client(rate_limit_per_minute=2)
    codes = [served.get("/api/search", params={"query": "q"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_guessing_the_key_counts_as_calls():
    served = client(api_key=KEY, rate_limit_per_minute=2)
    codes = [served.post("/api/ask", json=ASK).status_code for _ in range(3)]
    assert codes == [401, 401, 429]


def test_questions_at_once_are_capped_and_a_finished_one_makes_room():
    limits = Limits(settings(max_concurrent_runs=2))
    first, second = limits.begin(), limits.begin()
    with pytest.raises(Refused) as refused:
        limits.begin()
    assert refused.value.status == 429
    first.end()
    first.end()  # ending twice gives back one place, not two
    third = limits.begin()
    with pytest.raises(Refused):
        limits.begin()
    second.end(), third.end()


def test_the_daily_cap_counts_tokens_and_survives_a_restart(tmp_path):
    config = settings(tmp_path, daily_token_cap=100)
    limits = Limits(config)
    limits.begin().end(60)
    limits.begin().end(60)  # the run that crosses the cap is allowed to finish
    with pytest.raises(Refused, match="daily token cap"):
        limits.begin()
    limits.close()
    again = Limits(config)
    with pytest.raises(Refused, match="daily token cap"):
        again.begin()
    again.close()


def test_no_cap_means_no_file(tmp_path):
    limits = Limits(settings(tmp_path))
    limits.begin().end(10**9)
    assert not (tmp_path / "usage.db").exists()


def test_a_question_over_the_cap_is_refused_and_a_search_still_works(tmp_path):
    served = client(daily_token_cap=1, usage_path=tmp_path / "usage.db")
    assert served.post("/api/ask", json=ASK).status_code == 200  # 10 + 2 tokens per turn
    refused = served.post("/api/ask", json=ASK)
    assert refused.status_code == 429 and "daily token cap" in refused.json()["detail"]
    assert served.get("/api/search", params={"query": "q"}).status_code == 200


def test_mcp_ask_is_refused_over_the_cap_and_search_is_not(tmp_path):
    limits = Limits(settings(tmp_path, daily_token_cap=1))
    limits.begin().end(5)
    result, *_ = call("ask", {"question": "q"}, limits=limits)
    assert result.is_error and "daily token cap" in json.dumps([c.text for c in result.content])
    result, *_ = call("search", {"query": "q"}, limits=limits)
    assert not result.is_error


def test_tokens_spent_adds_the_planner_the_researchers_and_the_reviewer():
    answer = Answer(
        query="q",
        status=AnswerStatus.ANSWERED,
        prompt_tokens=100,
        completion_tokens=20,
        router_tokens=999,
        review=Review(enough=True, tokens=30),
    )
    assert tokens_spent(answer) == 150


def test_what_a_provider_said_is_logged_and_never_sent_back(caplog):
    error = UpstreamError(
        "router API answered 401: key sk-secret at https://x.example", "the router API answered 401"
    )
    with caplog.at_level("WARNING"):
        status, message = explain(error)
    assert (status, message) == (502, "the router API answered 401")
    assert "sk-secret" in caplog.text


def test_a_failing_router_reaches_a_caller_as_a_fixed_message():
    def broken(model, state, question):
        raise UpstreamError(
            "body with https://private.example/token", "the router API answered 500"
        )

    reply = client(router=broken).post("/api/ask", json=ASK)
    assert reply.status_code == 502
    assert reply.json()["detail"] == "the router API answered 500"
    assert "private.example" not in reply.text


def test_a_run_stops_when_the_client_goes_away():
    class Endless:
        def __init__(self):
            self.yielded, self.closed = 0, threading.Event()

        def stream(self, **arguments):
            try:
                while True:
                    self.yielded += 1
                    yield {"step": "tick"}
                    time.sleep(0.01)
            finally:
                self.closed.set()

    class Gone:
        def __init__(self):
            self.calls = 0

        async def is_disconnected(self):
            self.calls += 1
            return self.calls > 2

    limits = Limits(settings(max_concurrent_runs=1))
    endless = Endless()

    async def drink():
        ticket = limits.begin()
        return [item async for item in api._events(Gone(), endless, api.Ask(question="q"), ticket)]

    asyncio.run(drink())
    assert endless.closed.wait(5), "the run kept going after the client left"
    stopped_at = endless.yielded
    time.sleep(0.1)
    assert endless.yielded == stopped_at
    limits.begin().end()  # the place was given back


def test_serving_beyond_this_machine_needs_a_key_and_the_names_it_answers_to():
    api.check_bind("127.0.0.1", settings())
    api.check_bind("localhost", settings())
    with pytest.raises(ValueError, match="SANAD_API_KEY"):
        api.check_bind("0.0.0.0", settings())
    with pytest.raises(ValueError, match="SANAD_ALLOWED_HOSTS"):
        api.check_bind("0.0.0.0", settings(api_key=KEY))
    api.check_bind("0.0.0.0", settings(api_key=KEY, allowed_hosts="rag.example.org"))
    assert api.allowed_hosts(settings(allowed_hosts="a.example, b.example")) == [
        "127.0.0.1",
        "localhost",
        "a.example",
        "b.example",
    ]

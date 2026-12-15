"""A REST API over the same calls, for programs and for the demo page.

It listens on 127.0.0.1 only and turns away requests made by other web sites. To serve other
machines, set `SANAD_API_KEY` and `SANAD_ALLOWED_HOSTS`: every `/api` call then needs the key, and
the rate limit, the cap on questions at once and the optional daily token cap in `limits.py` apply.
TLS is left to the reverse proxy in front.
"""

import asyncio
import hmac
import json
import logging
import queue
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph.answerer import Answerer
from sanad_agentic_rag.models import Effort, SourceType
from sanad_agentic_rag.search.index import connect
from sanad_agentic_rag.search.query import Searcher
from sanad_agentic_rag.serve.limits import Limits, Refused, Ticket, tokens_spent
from sanad_agentic_rag.serve.views import (
    FAILURES,
    MAX_QUESTION,
    answer_view,
    explain,
    hadith_view,
    search_view,
)

HOST = "127.0.0.1"
LOCAL_HOSTS = ["127.0.0.1", "localhost"]
LOCAL_BINDS = [*LOCAL_HOSTS, "::1"]
PAGE = Path(__file__).with_name("ui.html")
FONT = Path(__file__).with_name("fonts") / "SanadQuran.woff2"
# The demo page may run its own script and style, use this server's font and talk to it.
# Nothing else loads.
PAGE_POLICY = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'none'"
)

log = logging.getLogger(__name__)


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=MAX_QUESTION)
    effort: Effort | None = None
    source: SourceType | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)

    def arguments(self) -> dict:
        return {
            "query": self.question,
            "sources": [self.source] if self.source else None,
            "effort": self.effort,
            "top_k": self.top_k,
        }


def _call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except FAILURES as error:
        status, message = explain(error)
        raise HTTPException(status, message) from None


def _begin(limits: Limits) -> Ticket:
    try:
        return limits.begin()
    except Refused as error:
        raise HTTPException(error.status, error.message) from None


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _events(
    request: Request, answerer: Answerer, asked: Ask, ticket: Ticket
) -> AsyncIterator[str]:
    """The run as server-sent events: `step` events, then one `answer` or `error`.

    The graph runs on a thread of its own: its stream must be read by the thread that started it,
    and a server reads a response from whichever thread is free. If the client goes away the run
    is stopped after the step it is in, so that nobody pays for an answer nobody reads.
    """
    steps: queue.Queue[str | None] = queue.Queue()
    gone = threading.Event()
    started = time.perf_counter()

    def run() -> None:
        tokens = 0
        stream = answerer.stream(**asked.arguments())
        try:
            for step in stream:
                if gone.is_set():
                    break
                if step["step"] == "answer":
                    tokens = tokens_spent(step["answer"])
                    view = answer_view(step["answer"], trace=True)
                    view["seconds"] = round(time.perf_counter() - started, 1)
                    steps.put(_event("answer", view))
                else:
                    steps.put(_event("step", step))
        except FAILURES as error:
            steps.put(_event("error", {"message": explain(error)[1]}))
        except Exception:
            log.exception("a streamed question failed")
            steps.put(_event("error", {"message": "the question could not be answered"}))
        finally:
            stream.close()
            ticket.end(tokens)
            steps.put(None)

    threading.Thread(target=run, daemon=True).start()
    checked = time.monotonic()
    try:
        while True:
            try:
                item = await asyncio.to_thread(steps.get, True, 0.5)
            except queue.Empty:
                item = ""
            if item is None:
                break
            # Looked at on a clock, not only when idle: a busy run would otherwise never be asked.
            if time.monotonic() - checked >= 0.25:
                checked = time.monotonic()
                if await request.is_disconnected():
                    break
            if item:
                yield item
    finally:
        gone.set()


def allowed_hosts(settings: Settings) -> list[str]:
    """This machine's names, then those the operator lists."""
    named = [host.strip() for host in settings.allowed_hosts.split(",") if host.strip()]
    return [*LOCAL_HOSTS, *named]


def create_app(
    answerer: Answerer,
    searcher: Searcher,
    hosts: list[str] | None = None,
    *,
    settings: Settings | None = None,
) -> FastAPI:
    settings = settings or Settings(_env_file=None)
    limits = Limits(settings)
    key = settings.api_key.get_secret_value().encode() if settings.api_key else None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        limits.close()

    app = FastAPI(
        title="sanad-agentic-rag",
        summary="Grounded retrieval; no model-written answers",
        lifespan=lifespan,
    )

    def refuse(error: Refused) -> JSONResponse:
        return JSONResponse({"detail": error.message}, error.status)

    @app.middleware("http")
    async def own_pages_only(request: Request, call_next):
        # A page from another site could otherwise spend your API credit through your browser.
        origin = request.headers.get("origin")
        foreign = origin and urlsplit(origin).netloc != request.headers.get("host")
        cross = request.headers.get("sec-fetch-site") in ("cross-site", "same-site")
        if request.url.path.startswith("/api/") and (foreign or cross):
            return JSONResponse({"detail": "requests from other sites are refused"}, 403)
        return await call_next(request)

    @app.middleware("http")
    async def key_and_rate(request: Request, call_next):
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        address = request.client.host if request.client else "unknown"
        client = f"ip:{address}"
        if key and request.url.path != "/api/health":
            given = request.headers.get("authorization", "").removeprefix("Bearer ").encode()
            if not hmac.compare_digest(given, key):
                try:
                    limits.hit(client)  # Guessing the key counts as calls.
                except Refused as error:
                    return refuse(error)
                return JSONResponse(
                    {"detail": "a valid API key is required"},
                    401,
                    headers={"www-authenticate": "Bearer"},
                )
            client = "key"
        try:
            limits.hit(client)
        except Refused as error:
            return refuse(error)
        return await call_next(request)

    # Refuses other host names, so a web name pointed at this machine gets nothing.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts or allowed_hosts(settings))

    @app.get("/", include_in_schema=False)
    def page() -> HTMLResponse:
        html = PAGE.read_text(encoding="utf-8")
        return HTMLResponse(html, headers={"content-security-policy": PAGE_POLICY})

    @app.get("/fonts/SanadQuran.woff2", include_in_schema=False)
    def font() -> FileResponse:
        return FileResponse(FONT, media_type="font/woff2")

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "search_index": connect(searcher.settings.opensearch_url).ping()}

    @app.post("/api/ask")
    def ask(asked: Ask) -> dict:
        started = time.perf_counter()
        ticket = _begin(limits)
        tokens = 0
        try:
            answer = _call(answerer.answer, **asked.arguments())
            tokens = tokens_spent(answer)
        finally:
            ticket.end(tokens)
        view = answer_view(answer, trace=True)
        view["seconds"] = round(time.perf_counter() - started, 1)
        return view

    @app.post("/api/ask/stream")
    def ask_stream(asked: Ask, request: Request) -> StreamingResponse:
        ticket = _begin(limits)
        return StreamingResponse(
            _events(request, answerer, asked, ticket), media_type="text/event-stream"
        )

    @app.get("/api/search")
    def search(
        query: Annotated[str, Query(min_length=1, max_length=MAX_QUESTION)],
        source: SourceType | None = None,
        top_k: Annotated[int | None, Query(ge=1, le=20)] = None,
    ) -> dict:
        sources = [source] if source else None
        return search_view(_call(searcher.search, query, sources, top_k=top_k))

    @app.get("/api/ayah/{sura}/{aya}")
    def ayah(sura: int, aya: int) -> dict:
        return search_view(_call(searcher.lookup, f"{sura}:{aya}"))

    @app.get("/api/hadith/{hadith_id}")
    def hadith(hadith_id: int) -> dict:
        return hadith_view(_call(searcher.get_hadith, hadith_id))

    return app


def check_bind(host: str, settings: Settings) -> None:
    """Refuse to listen beyond this machine without a key and the names it is reached by."""
    if host in LOCAL_BINDS:
        return
    if not settings.api_key:
        raise ValueError(
            f"serving on {host} needs SANAD_API_KEY, or anyone could spend your credit"
        )
    if not allowed_hosts(settings)[len(LOCAL_HOSTS) :]:
        raise ValueError(f"serving on {host} needs SANAD_ALLOWED_HOSTS, the names it is reached by")


def run(port: int, settings: Settings | None = None, host: str = HOST) -> None:
    """Serve until interrupted: on this machine only, unless a host, a key and names are given."""
    import uvicorn

    settings = settings or Settings()
    check_bind(host, settings)
    searcher = Searcher(settings)
    with Answerer(settings, searcher=searcher) as answerer:
        app = create_app(answerer, searcher, settings=settings)
        uvicorn.run(app, host=host, port=port)

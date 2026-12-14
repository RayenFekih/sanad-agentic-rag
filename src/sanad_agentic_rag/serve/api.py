"""A REST API over the same calls, for programs and for the demo page.

It is for the machine it runs on: no accounts and no rate limits, so it listens on 127.0.0.1 only
and turns away requests made by other web sites.
"""

import json
import logging
import queue
import threading
import time
from collections.abc import Iterator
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


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _events(answerer: Answerer, asked: Ask) -> Iterator[str]:
    """The run as server-sent events: `step` events, then one `answer` or `error`.

    The graph runs on a thread of its own: its stream must be read by the thread that started it,
    and a server reads a response from whichever thread is free.
    """
    steps: queue.Queue[str | None] = queue.Queue()
    started = time.perf_counter()

    def run() -> None:
        try:
            for step in answerer.stream(**asked.arguments()):
                if step["step"] == "answer":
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
            steps.put(None)

    threading.Thread(target=run, daemon=True).start()
    while (item := steps.get()) is not None:
        yield item


def create_app(answerer: Answerer, searcher: Searcher, hosts: list[str] | None = None) -> FastAPI:
    app = FastAPI(title="sanad-agentic-rag", summary="Grounded retrieval; no model-written answers")

    @app.middleware("http")
    async def own_pages_only(request: Request, call_next):
        # A page from another site could otherwise spend your API credit through your browser.
        origin = request.headers.get("origin")
        foreign = origin and urlsplit(origin).netloc != request.headers.get("host")
        cross = request.headers.get("sec-fetch-site") in ("cross-site", "same-site")
        if request.url.path.startswith("/api/") and (foreign or cross):
            return JSONResponse({"detail": "requests from other sites are refused"}, 403)
        return await call_next(request)

    # Refuses other host names, so a web name pointed at this machine gets nothing.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts or LOCAL_HOSTS)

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
        view = answer_view(_call(answerer.answer, **asked.arguments()), trace=True)
        view["seconds"] = round(time.perf_counter() - started, 1)
        return view

    @app.post("/api/ask/stream")
    def ask_stream(asked: Ask) -> StreamingResponse:
        return StreamingResponse(_events(answerer, asked), media_type="text/event-stream")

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


def run(port: int, settings: Settings | None = None) -> None:
    """Serve on this machine until interrupted."""
    import uvicorn

    settings = settings or Settings()
    searcher = Searcher(settings)
    with Answerer(settings, searcher=searcher) as answerer:
        uvicorn.run(create_app(answerer, searcher), host=HOST, port=port)

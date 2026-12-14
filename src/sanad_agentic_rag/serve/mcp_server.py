"""An MCP server, so other agents can ask, search and look up records.

It speaks MCP on stdin and stdout, so nothing here may print. `ask` runs the whole guarded
workflow. `search` and the lookups use no chat model and no router.
"""

from typing import Annotated, Any

import httpx
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from openai import OpenAIError
from opensearchpy import OpenSearchException
from pydantic import Field

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.graph.answerer import Answerer
from sanad_agentic_rag.models import Effort, SourceType
from sanad_agentic_rag.search.query import Searcher
from sanad_agentic_rag.serve.views import MAX_QUESTION, answer_view, hadith_view, search_view

INSTRUCTIONS = """\
Grounded retrieval over the Quran (with al-Muyassar tafsir) and hadith from HadeethEnc. Texts are
in Arabic; ask in Arabic for the best results. No tool writes an answer: each returns stored
records. When you use one, quote its text exactly as returned, give its reference, grade and
attribution, and do not fill in a grade that is missing. Do not present any result as a religious
ruling or fatwa; send personal questions to a qualified scholar."""

UNROUTED = (
    " This uses no chat model and no safety routing: it does not check what was asked. "
    "Use `ask` for a question from an end user."
)

Query = Annotated[str, Field(min_length=1, max_length=MAX_QUESTION)]


def _call(function, *args, **kwargs):
    """Run a library call, turning its failures into messages that are safe to send back."""
    try:
        return function(*args, **kwargs)
    except OpenSearchException:
        raise ToolError("the search index did not answer; is OpenSearch running?") from None
    except (OpenAIError, httpx.HTTPError) as error:
        raise ToolError(f"a model API call failed ({type(error).__name__})") from None
    except ValueError as error:
        raise ToolError(str(error)[:200]) from None


def build_server(answerer: Answerer, searcher: Searcher) -> MCPServer:
    server = MCPServer("sanad-agentic-rag", instructions=INSTRUCTIONS)

    @server.tool(
        description="Answer a question with evidence: a router decides what the message is, agents "
        "search and pick records, and refusals (a personal ruling, distress, off-topic) come back "
        "with a fixed message and no texts. `effort` sets how much runs: minimal uses no chat "
        "model and reviews nothing; low, medium (default) and high search progressively more."
    )
    def ask(
        question: Query, effort: Effort | None = None, source: SourceType | None = None
    ) -> dict[str, Any]:
        sources = [source] if source else None
        return answer_view(_call(answerer.answer, question, sources, effort=effort))

    @server.tool(description="Search the Quran and hadith by meaning and words." + UNROUTED)
    def search(
        query: Query,
        source: SourceType | None = None,
        top_k: Annotated[int | None, Field(ge=1, le=20)] = None,
    ) -> dict[str, Any]:
        sources = [source] if source else None
        return search_view(_call(searcher.search, query, sources, top_k=top_k))

    @server.tool(description="The tafsir passage that holds one ayah, by sura and ayah number.")
    def get_ayah(
        sura: Annotated[int, Field(ge=1, le=114)], aya: Annotated[int, Field(ge=1)]
    ) -> dict[str, Any]:
        return search_view(_call(searcher.lookup, f"{sura}:{aya}"))

    @server.tool(description="One hadith record from HadeethEnc, by its number.")
    def get_hadith(hadith_id: Annotated[int, Field(ge=1)]) -> dict[str, Any]:
        return hadith_view(_call(searcher.get_hadith, hadith_id))

    return server


def run(settings: Settings | None = None) -> None:
    """Serve over stdio until the client closes it."""
    settings = settings or Settings()
    searcher = Searcher(settings)
    with Answerer(settings, searcher=searcher) as answerer:
        build_server(answerer, searcher).run("stdio")

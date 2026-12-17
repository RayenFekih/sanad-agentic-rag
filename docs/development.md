# Development

Part of the [sanad-agentic-rag README](../README.md).

## Development

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ruff check .
uv run ruff format .
uv run pytest
```

Long commands are collected in a [justfile](../justfile). Install [just](https://just.systems) once
(`winget install Casey.Just`), then `just` lists them: `just check`, `just up`, `just ask "..."`.
Its recipes also set `LANGSMITH_TRACING=false`.

### Seeing the graph

[LangGraph Studio](https://docs.langchain.com/oss/python/langgraph/studio) draws the graph and
steps through a question node by node. It reads [langgraph.json](../langgraph.json).

1. Put `LANGSMITH_API_KEY` in your `.env` (a free [LangSmith](https://smith.langchain.com) account).
   The same file holds your router, chat and embedding settings, which the server also loads.
2. For a question that is searched, start OpenSearch first: `just up`. Greetings, refused routes and
   `2:255` need no OpenSearch.
3. `just studio` (or `uv run langgraph dev`) starts a local server and opens Studio in your browser.
   Studio is a page on smith.langchain.com that connects to the server on your machine.
4. Choose the graph `sanad`. Enter the input as `{"query": "ما حكم الربا؟"}` and submit. The nodes
   light up in turn: `lookup`, `route`, `planner`, then `quran_researcher` and `hadith_researcher`
   together, then `reviewer` (a follow-up runs a researcher again, and the reviewer after it), and
   `assemble` last. Click a node to see its input and output. The finished `answer`
   is in the state.
5. You can edit a state and rerun from any node, which is useful for trying a changed prompt.

`just studio` keeps `LANGSMITH_TRACING` off, so questions and found texts are not sent to
LangSmith: the key is only used to sign in. Your browser does show them.

### The diagrams

Three pictures are generated, so they can be redrawn after a change:

| File | Made by | Run |
|---|---|---|
| [linkedin.gif](linkedin.gif), the animated flow with the guards and the stack | [diagram.py](diagram.py) | `uv run docs/diagram.py --social docs/linkedin.gif` |
| [flow.gif](flow.gif), the older, flow-only animation | [diagram.py](diagram.py) | `uv run docs/diagram.py` (uses an installed Edge, or `--browser chrome`) |
| [demo.png](demo.png), the demo page mid-run | [diagram.py](diagram.py) | `uv run docs/diagram.py --demo docs/demo.png` (a fake server, no API calls) |
| [architecture.svg](architecture.svg), the layers and frameworks | [architecture.py](architecture.py) | `python docs/architecture.py` (no dependencies) |

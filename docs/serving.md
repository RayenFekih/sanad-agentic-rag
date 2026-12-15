# Using and serving it

From Python, from other agents over MCP, over HTTP, with the demo page, and what protects a server others can reach. Part of the [sanad-agentic-rag README](../README.md).

## Using it from other projects

| From | Use | Good for |
|---|---|---|
| Python | `answer()`, `Answerer`, `Searcher` | Your own application, in the same process |
| Another agent | [the MCP server](#using-it-from-other-agents-mcp) | Grounded lookups as tools |
| Any language | [the REST API](#using-it-over-http) | A service on the same machine |

All three return stored records with their attributions. None returns a model-written answer.

## Using it from other agents (MCP)

An [MCP](https://modelcontextprotocol.io) server gives other agents grounded, referenced records.
It needs the data loaded and indexed, OpenSearch running (`just up`) and your `.env`. It talks over
stdin and stdout, so the client starts it itself:

```json
{
  "mcpServers": {
    "sanad": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/sanad-agentic-rag", "--extra", "mcp",
               "sanad-agentic-rag", "mcp"]
    }
  }
}
```

With Claude Code:
`claude mcp add sanad -- uv run --directory /path/to/sanad-agentic-rag --extra mcp sanad-agentic-rag mcp`

`--directory` matters: the settings and data paths are relative to the project folder.

| Tool | What it returns | Chat model and router |
|---|---|---|
| `ask(question, effort, source)` | The whole workflow: selected records, or a refusal | Yes (`minimal`: router only) |
| `search(query, source, top_k)` | Search results, not reviewed | No |
| `get_ayah(sura, aya)` | The tafsir passage holding that ayah | No |
| `get_hadith(hadith_id)` | One hadith record | No |

- Every result carries the stored text, grade and attribution. A missing grade stays `null`.
- Nothing a model wrote is returned, so there is nothing to mistake for evidence.
- `search` and the lookups skip the router: they do not check what was asked.
- The server asks the calling agent to quote records verbatim and not to present them as a ruling.
  That is a request, not a guarantee. What the calling agent writes is its own.

## The demo page

```bash
just up
just serve          # then open http://127.0.0.1:8000
```

![The demo page while a question is being researched: a timeline shows the router, the planner's searches and the two researchers at work.](demo.png)

Ask a question and watch the router, the planner, the researchers and the reviewer work, then read
the records: Uthmani ayat, tafsir, and hadith with their grade, attribution and reference. **Compare
with** runs the same question at a second effort level, side by side, with time and tokens. The page
is one file with no build step, loads nothing from elsewhere, and shows every text as text.

The Uthmani text is in the King Fahd Complex Hafs encoding, which writes the mushaf's open
tanween with code points that ordinary fonts draw as other marks. The page therefore ships its own
font, **Sanad Quran**: Scheherazade New with those three code points pointed at the right shapes
([how it is built](../src/sanad_agentic_rag/serve/fonts/build.py)). The text itself is untouched. If you
show these ayat in your own interface, you need a font that handles this encoding.

## Using it over HTTP

The same server, without the page:

```bash
just up
just serve          # or: uv run --extra serve sanad-agentic-rag serve --port 8000
```

| Request | What it does |
|---|---|
| `POST /api/ask` | The whole workflow. Body: `question`, and optionally `effort`, `source`, `top_k` |
| `POST /api/ask/stream` | The same, as server-sent events: a `step` for each thing that happens, then `answer` or `error` |
| `GET /api/search?query=&source=&top_k=` | Search results, not reviewed. No router |
| `GET /api/ayah/{sura}/{aya}`, `GET /api/hadith/{id}` | One record |
| `GET /api/health` | Whether the server and the search index answer |

Interactive documentation is at `http://127.0.0.1:8000/docs`.

```bash
curl -N http://127.0.0.1:8000/api/ask/stream -H "content-type: application/json" \
  -d '{"question": "ما فضل الصبر؟", "effort": "medium"}'
```

- An `ask` reply has the records as stored, their attributions, and apart from them a `trace`: the
  route, the searches planned, the tools run, the reviewer's requests and the token counts. **Queries
  and reasons in the trace and in the steps are written by a model. They are not evidence.**
- No step before `answer` carries source text.
- The same calls are in the library: `Answerer.stream(...)` yields the steps.

By default it is for your own machine: it listens on `127.0.0.1` only, refuses other host names and
requests made by other web sites, and limits a question to 2,000 characters. Every question costs
API calls. To serve other people, see [Security and limits](#security-and-limits).

## Security and limits

What protects a server that others can reach, and what does not. Each part is a setting; nothing
here needs code.

**Serving beyond your machine.** `serve --host 0.0.0.0` refuses to start unless both are set:

| Setting | Default | What it does |
|---|---|---|
| `SANAD_API_KEY` | unset | Every `/api` call needs `Authorization: Bearer <key>`. The demo page has a field for it, kept for the browser tab only. One shared key, not accounts |
| `SANAD_ALLOWED_HOSTS` | unset | Comma-separated names the server answers to, besides `localhost` |
| `SANAD_RATE_LIMIT_PER_MINUTE` | 30 | Calls per client a minute, counted per key, or per address without a key. Wrong keys count |
| `SANAD_MAX_CONCURRENT_RUNS` | 4 | Questions answered at once, by everyone |
| `SANAD_DAILY_TOKEN_CAP` | unset | Chat tokens all questions may use a day (UTC), counted in `data/usage.db`. Past it only `ask` is refused. Unset: no cap |
| `SANAD_CHAT_MAX_OUTPUT_TOKENS` | 8000 | The most one chat call may write. Needs a provider that accepts `max_completion_tokens` |
| `SANAD_CHAT_TIMEOUT` | 60 | Seconds to wait for one chat call |

TLS is left to the reverse proxy in front. Behind a proxy every request seems to come from the
proxy, so set a key, or the rate limit becomes one shared bucket. The MCP server has no network
address and no key; the same limits still bound an agent that loops.

**Screening what is asked.** The router's `injection` route is always on. Three optional screens
run before it, each in its own extra and off by default:

| Setting | Extra | What it does |
|---|---|---|
| `SANAD_GUARD_HORIZON` | `guard-detector` | A small classifier on your CPU ([Horizon-Labs prompt-injection-guard](https://huggingface.co/Horizon-Labs/prompt-injection-guard-base), Apache-2.0). About 675 MB, downloaded once, pinned to one revision. A message it flags never reaches the router |
| `SANAD_GUARD_RULES` | `guard` | [NeMo Guardrails](https://github.com/NVIDIA-NeMo/Guardrails): a regex rail for text that imitates a system message, and a check that each tool call an agent makes names an offered tool and fits its schema. No model, no network |
| `SANAD_GUARD_PII` | `guard-pii` | NeMo's sensitive data rail masks emails and phone numbers before any provider sees them. A demonstration: it needs the 425 MB English spaCy model, which is not on PyPI (`uv pip install "en-core-web-lg @ https://github.com/explosion/spacy-models/releases/download/en_core_web_lg-3.8.0/en_core_web_lg-3.8.0-py3-none-any.whl"`; a later `uv sync` removes it), and finds only what the patterns match |

A screen that cannot start or breaks is skipped with a warning, so a missing download never takes
the service down. NeMo's usage reporting is switched off.

**What a caller is told.** A failing model API gives a fixed message ("the router API answered
401"); the provider's reply, with its address, goes to the log only. A closed browser tab stops the
run after the step it is in.

**Measured, and not.** [eval/guard_report.md](../eval/guard_report.md) holds the numbers, a mapping to
the OWASP LLM risks and what is left open. In short: on our 40 Arabic attacks the router stops 37
and Horizon 31; the two together miss two, which only code can defend. The sets are small, written
by us, and the router's score is likely flattering. Nothing here is a guarantee.

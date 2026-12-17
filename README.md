# sanad-agentic-rag

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)

An open-source **agentic RAG over Islamic sources** (the Quran with tafsir, and hadith). Other
projects can reuse it for grounded, referenced retrieval: agents search and choose the evidence,
and **no model writes an answer**. Every text returned is copied from the stored sources, with its
reference, grade and attribution, or is a fixed message.

## How a question is answered

<p align="center">
  <img src="docs/linkedin.gif" width="640" alt="A question passes the guardrails (access limits, NeMo Guardrails, Presidio, a prompt-injection classifier), then a lookup, a router and a planner. A Quran researcher and a hadith researcher use their tools in parallel, a reviewer may ask for one more search, code checks the picks, and the answer is built from stored records. The open-source stack is listed underneath.">
</p>

A reference like `2:255` or a quoted phrase is looked up directly with no model. Anything else goes
through the router, which picks one of eight routes: search, a general ruling question, or a fixed
refusal (personal ruling, out of scope, writing request, distress, greeting, injection). An
**effort** setting (`minimal`, `low`, `medium`, `high`) decides how much runs. Details, the effort
table and every limit are in [Asking](docs/asking.md).

## What you get

- **Grounded:** results are stored records as published. A missing grade stays missing. Nothing is
  paraphrased, summarised or invented.
- **Agentic where it helps:** a router decides what a message is, a planner writes searches, a
  Quran researcher and a hadith researcher use tools to pick evidence, and a reviewer may ask for
  one more search. Code checks every pick.
- **Careful with sensitive questions:** personal rulings, distress, off-topic requests and prompt
  injection get a fixed message instead of a search.
- **Reusable three ways:** a Python library, an [MCP server](docs/serving.md#using-it-from-other-agents-mcp)
  and a [REST API](docs/serving.md#using-it-over-http) with a demo page.
- **Safe to expose, if you choose to:** optional API key, rate and spend limits, and screens
  (NeMo Guardrails, a local injection classifier). All off by default.
- **Bring your own models:** any OpenAI-compatible chat and embeddings API, plus a
  [TypeSafe Jev](https://docs.typesafe.ai) router.

## Principles

- **Not a mufti.** It reports evidence and attributed positions. It does not issue rulings, and its
  output is not a fatwa. Take personal questions to a qualified scholar.
- **Source text is never rewritten.** Quotations come from the stored source, not from a model.
- **Every claim needs a reference.** When the evidence is not enough, the answer says so.
- **Gradings are reported, never inferred.**

## Architecture

![Architecture: callers reach a Python library, an MCP server or a REST API with access limits; optional guards and the Jev router screen each message; LangGraph agents search OpenSearch and SQLite; model providers are external APIs you choose.](docs/architecture.svg)

Green boxes are this project, purple ones are optional guards, blue ones hold data, and dashed ones
are external APIs you choose and bring a key for. The legend under the picture lists the rest.

## Quick start

You need Python 3.12, [uv](https://docs.astral.sh/uv/), Docker (for OpenSearch), and API keys for
embeddings, chat and the router. No source data is included: download it first, under each
publisher's terms ([where to get it](docs/data-and-search.md#loading-the-data)).

```bash
uv sync
cp .env.example .env            # then add your keys
just ingest                     # load the four source files
just up                         # start OpenSearch
just index                      # embed the texts (sends them to your embedding provider) and index
uv run sanad-agentic-rag ask "كيف يتوضأ المسلم؟"
```

Embedding costs money: `uv run sanad-agentic-rag index --dry-run` shows the estimate and sends
nothing. [Full setup](docs/data-and-search.md).

## Use it

| From | How | Good for |
|---|---|---|
| Python | `answer()`, `Answerer`, `Searcher` | Your own application |
| Another agent | [MCP server](docs/serving.md#using-it-from-other-agents-mcp): `ask`, `search`, `get_ayah`, `get_hadith` | Grounded lookups as tools |
| Any language | [REST API](docs/serving.md#using-it-over-http), with streaming | A service |
| A person | [Demo page](docs/serving.md#the-demo-page): `just serve` | Watching the agents work |

![The demo page while a question is researched: a timeline shows the router, the planner's searches and the two researchers at work.](docs/demo.png)

## Safe to expose

By default it listens on `127.0.0.1` only. To serve others it requires `SANAD_API_KEY` and
`SANAD_ALLOWED_HOSTS`, and then applies a rate limit, a cap on questions at once and an optional
daily token cap. Optional screens run before the router. Errors shown to callers hide provider
details. What is covered, what is not and the mapping to the OWASP LLM risks are in
[Security and limits](docs/serving.md#security-and-limits) and the
[guard report](eval/guard_report.md).

## How well does it work

Small sets, mostly single runs, written by us: smoke tests, not benchmarks. **No scholar has
reviewed any output**, and none of the numbers measures religious correctness.

| Measure | Result |
|---|---|
| Expected record found at `medium` effort (82 answerable questions) | 66 |
| Same at `low` and `minimal` | 59 and 59 |
| Injection: Arabic attacks stopped (40) | router 37, local classifier 31, together 38 (worked out from the lists) |
| Injection: [garak](https://github.com/NVIDIA/garak) English prompts stopped by the classifier (100) | 97 (likely flattering) |

Reports: [overview](eval/README.md) · [retrieval](eval/report.md) · [router](eval/routes_report.md)
· [answers](eval/answers_report.md) · [effort levels](eval/effort_report.md) ·
[guards](eval/guard_report.md).

## Documentation

| Page | What is in it |
|---|---|
| [Data and search](docs/data-and-search.md) | Loading the sources, embedding, OpenSearch, searching, filters |
| [Asking](docs/asking.md) | Routes, effort levels, researchers, reviewer, settings |
| [Using and serving it](docs/serving.md) | Library, MCP, REST, demo page, security and limits |
| [Evaluation](docs/evaluation.md) | Running the measurements |
| [Development](docs/development.md) | Checks, LangGraph Studio, regenerating the diagrams |

## Status

Early. Storage, search, routing, research, evidence selection, the three interfaces and the
guards work. Not yet: user accounts (there is one optional shared key) and OpenTelemetry tracing.
Gradings and attributions are shown as published, and the models can be wrong: a refusal can be
missed or misplaced, and a returned record may not answer the question.

## Attribution

- Quran text (Uthmani) and al-Muyassar tafsir: **Source: QuranEnc.com**
- Hadith: **Source: HadeethEnc.com**
- Modern-spelling Quran text: **[Tanzil Project](https://tanzil.net)**, Creative Commons
  Attribution 3.0. The text may not be changed. Its copyright notice is stored in the database next
  to the text, and updates are listed at [tanzil.net/updates](https://tanzil.net/updates/).

The logos in the architecture picture come from [Simple Icons](https://simpleicons.org) (CC0); the
marks belong to their owners.

The demo page's font is a modified version of
[Scheherazade New](https://software.sil.org/scheherazade/) by SIL Global, under the
[SIL Open Font License 1.1](src/sanad_agentic_rag/serve/fonts/OFL.txt).

## License

The code is licensed under [Apache-2.0](LICENSE). Source data is not part of this repository and
remains under its publishers' own terms.

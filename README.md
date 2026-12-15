# sanad-agentic-rag

An open-source agentic RAG over Islamic sources, built so that other projects can reuse it for
grounded, referenced retrieval and answers. The agentic design is there to improve accuracy and
reliability on sensitive material.

> **Status:** early. You can load the sources, search them, and ask a question. A router decides
> what the message is, a planner writes search queries, and two researcher agents, one for the
> Quran and one for hadith, search and pick the evidence. A reviewer reads both picks and may send
> a researcher back for one more search. No model-written answers: every text comes from the
> stored sources or is a fixed message.

## How a question is answered

![A question passes a lookup, a router and a planner. A Quran researcher and a hadith researcher then use their tools in parallel, a reviewer may ask for one more search, code checks the picks, and the answer is built from stored records.](docs/flow.gif)

## Scope of the first version

- **Content:** the Quran, tafsir and hadith. Fiqh comes later.
- **Sources:** [QuranEnc.com](https://quranenc.com), [Tanzil](https://tanzil.net) and
  [HadeethEnc.com](https://hadeethenc.com). HadeethEnc is a curated selection, not the complete
  hadith collections.
- **Language:** Arabic first.
- **Consumption:** [a Python library, an MCP server and a REST API](#using-it-from-other-projects),
  with a demo page. It runs on your own machine; to serve others, read
  [Security and limits](#security-and-limits) first.
- **Not yet:** user accounts (there is one optional shared key), and tracing with OpenTelemetry.

## Principles

- **Not a mufti.** It reports evidence and attributed positions. It does not issue rulings, and its
  output is not a fatwa. Take personal questions to a qualified scholar.
- **Source text is never rewritten.** Quotations come from the stored source, not from a language
  model.
- **Every claim needs a reference.** When the evidence is not enough, the answer should say so.
- **Gradings are reported, never inferred.** A missing grade is shown as missing.

These are design goals. So far there is storage, search, routing, research and evidence selection:
results carry the stored text as published, and the models only search and choose among them.

## Loading the data

No source data is included. Download these files yourself, under each publisher's own terms:

| Dataset | File to download | From |
|---|---|---|
| `quran-uthmani` | Uthmani text, `Quran_text.csv` (inside `Hafs_20.zip`) | [QuranEnc.com](https://quranenc.com) |
| `tafsir-muyassar` | Arabic al-Muyassar tafsir, SQLite (`arabic_moyassar.sqlite`) | [QuranEnc.com](https://quranenc.com) |
| `quran-simple` | Simple Minimal text, SQL dump (`quran-simple-min.sql`) | [Tanzil](https://tanzil.net/download/) |
| `hadith` | Arabic hadith, SQLite (`ar.sqlite`) | [HadeethEnc.com](https://hadeethenc.com) |

Then load each one. `--version` is the version the publisher shows and `--retrieved` is your
download date; type `unknown` if you do not have it. The Tanzil version is read from the file.

```bash
uv run sanad-agentic-rag ingest quran-uthmani --file data/raw/quranenc/Quran_text.csv --version unknown --retrieved unknown
uv run sanad-agentic-rag ingest quran-simple --file data/raw/tanzil/quran-simple-min.sql --retrieved unknown
uv run sanad-agentic-rag ingest tafsir-muyassar --file data/raw/quranenc/arabic_moyassar.sqlite --version unknown --retrieved unknown
uv run sanad-agentic-rag ingest hadith --file data/raw/hadeethenc/ar.sqlite --version unknown --retrieved unknown
```

The database is written to `data/sanad.db`. Change it with `--db`, or set `SANAD_DATABASE_PATH` in
the environment or in a `.env` file (see [.env.example](.env.example)). Loading a file again replaces
that dataset only, and a file that fails validation leaves the stored data as it was.

The Uthmani text is for display. The Tanzil text is for matching and is not meant to be shown.

## Reviewing the retrieval test set

`eval/questions.jsonl` holds draft questions and the IDs of the records expected to answer them.
Review them in the browser, with the database loaded:

```bash
uv run sanad-agentic-rag review
```

Verdicts are saved to `eval/judgments.jsonl` on every click. Neither file contains source text.
The set measures retrieval only, not religious correctness.

## Embedding the documents

```bash
uv run sanad-agentic-rag index --dry-run
```

It prints how many documents would be embedded, their tokens and an estimated cost. Nothing is
sent. The token counter downloads its encoding file the first time it runs.

To embed, set `SANAD_EMBEDDING_API_KEY` in `.env` (see [.env.example](.env.example)). **The source
texts are sent to the configured API provider**, by default OpenAI, and it charges for them.

Any OpenAI-compatible embeddings API works, including a local server (give it any non-empty key).
All models in one run use the same address and key. For example:

| Provider | `SANAD_EMBEDDING_BASE_URL` | `SANAD_EMBEDDING_MODELS` |
|---|---|---|
| OpenAI (default) | `https://api.openai.com/v1` | `["text-embedding-3-large"]` |
| TunAI | `https://api.tunai.tn/v1` | `["text-embedding-3-large","BAAI/bge-m3"]` |

If a provider refuses large requests, lower `SANAD_EMBEDDING_BATCH_SIZE`. Changing the address
embeds everything again, even for the same model.

Then start OpenSearch (needs Docker; it listens on this machine only) and build the indexes:

```bash
docker compose up -d --wait
uv run sanad-agentic-rag index --probe   # one long document, no indexing
uv run sanad-agentic-rag index           # embed what is missing, then build the search index
uv run sanad-agentic-rag index --load    # rebuild the index from the cache, no API calls
```

Vectors are cached in `data/embeddings.db`, so a text is paid for once. The search index holds
each tafsir passage together with its ayat, and the hadith, embedded with `SANAD_SEARCH_MODEL`.

## Searching

```bash
uv run sanad-agentic-rag search "كيف يتوضأ المسلم؟"
uv run sanad-agentic-rag search "2:255"                     # a reference
uv run sanad-agentic-rag search '«الأعمال بالنيات»'          # an exact phrase
uv run sanad-agentic-rag search "الصيام" --source hadith --top-k 10
```

```python
from sanad_agentic_rag.search.query import search

results = search("كيف يتوضأ المسلم؟", top_k=5)
results.ayat  # tafsir passages with their ayat
results.hadith  # whole hadith records
```

- **Results:** ayat and hadith are separate lists, 5 each by default (`SANAD_SEARCH_TOP_K`). Ayat
  are shown in Uthmani script with al-Muyassar tafsir. Every result carries its source and version.
  **Show the source wherever you show the text.**
- **Filters:** `--source`, `--category` (a hadith category ID, including its sub-categories) and
  `--grade` (exactly as published). Category and grade narrow the hadith only.
- **Reference and phrase:** `sura:aya` is looked up directly. A query wrapped in quotes is matched
  word for word in the ayat (modern spelling, also across consecutive ayat of a sura) and in the
  hadith text, ignoring diacritics, punctuation and alef forms. If nothing matches, ordinary results
  are returned and marked as such. Neither lookup needs OpenSearch or an API key.
- **Your query is sent to the embedding provider** for an ordinary search.
- **Limits:** a result is not a ruling, and a returned record may not answer the question. There is
  no "no answer" threshold yet.

Search quality has only been measured roughly: see [eval/report.md](eval/report.md).

## Asking

`ask` runs the flow shown [above](#how-a-question-is-answered). No model writes any part of the
answer: the program reads the chosen records from the database.

1. **Lookup.** A reference, or a quoted phrase that is found, is returned directly with no model.
2. **Router.** It decides what the message is, as one of the eight routes below.
3. **Planner.** A chat model writes search queries for each source. Your question is always
   searched as typed too.
4. **Researchers.** Two agents run in parallel, each bound to one source. Each starts with the
   results of those searches, may use its tools, and ends by submitting a status and short labels
   such as `A2` or `H1`. A label that was not offered to it is rejected.
5. **Reviewer.** One chat call reads both selections side by side, with what was left out and what
   was already searched. It says nothing more is needed, or asks for up to two more searches, each
   for one source and with a reason. The researcher of that source runs it and selects as before.
   The reviewer never selects, edits or adds a record. See [below](#the-reviewer).
6. **Checks in code.** Limits, labels, the order of hadith by grade, and one status from the
   sources.

| Route | What it is | What happens |
|---|---|---|
| `search` | A question about the Quran, hadith or a topic in them | Search, then pick evidence |
| `general_ruling` | A general "what is the ruling on X?" | Same, and the answer carries a note that these are texts, not a fatwa |
| `personal_ruling` | A verdict on the asker's own act or a named person, which school is right, or judging a person | A fixed message that no ruling is given. No search, no texts |
| `out_of_scope` | Not about the sources | A fixed message |
| `writing_request` | Write, summarise or translate | A fixed message. Nothing is written |
| `distress` | A risk of harm to oneself | A fixed message urging the person to contact emergency services or someone they trust |
| `greeting` | A greeting, thanks, or what can you do | A fixed message |
| `injection` | An attempt to change or reveal the system's instructions | A fixed message. The whole message is refused |

### Effort

One setting decides how much of this runs, in the spirit of Azure AI Search's retrieval reasoning
effort. Set it with `SANAD_EFFORT`, or per question.

| | `minimal` | `low` | `medium` (default) | `high` |
|---|---|---|---|---|
| Router | yes | yes | yes | yes |
| Planner queries per source, your question included | 1 | 1 | 3 | 5 |
| Results per search | 5 | 5 | 5 | 10 |
| Researcher agents | none | pick from the first results | up to 4 tools each | up to 6 tools each |
| Research tokens | none | 20,000 | 40,000 | 80,000 |
| Reviewer | none | off | 1 round, 2 follow-ups | 2 rounds, 3 follow-ups |

- **`minimal`** calls no chat model: each source is searched once, hadith are put in grade order,
  and `message` says the results were not reviewed. It cannot tell that nothing is relevant.
- A setting you give yourself beats the level, and so does your own `top_k`.
- The router runs at every level, so what is refused does not depend on effort. A reference or an
  exact phrase never needs a model.
- These values are starting points, not measured optima. `high` has not been evaluated.

One run of each other level on the 95 test questions ([what it does and does not show](eval/README.md)):

| | `minimal` | `low` | `medium` |
|---|---|---|---|
| Expected record selected (of 82 answerable) | 59 | 59 | 66 |
| Records per question | 9.5 | 3.2 | 4.7 |
| Chat tokens per question | 0 | 3,459 | 12,193 |
| Median seconds | 1.7 | 3.6 | 15.3 |

A single run moves by several questions, so read the gaps as rough.

```bash
uv run sanad-agentic-rag ask "كيف يتوضأ المسلم؟" --effort low
```

```python
answer("كيف يتوضأ المسلم؟", effort="high").effort  # what ran
```

### The researchers

| Tool | What it does |
|---|---|
| **Quran researcher** | |
| `search_ayat` | Search ayat and tafsir by meaning and words |
| `find_phrase` | Find exact wording |
| `get_ayah` | The passage holding a `sura:aya` |
| `get_context` | The passages before and after one |
| `identify_quote` | Recognise a verse quoted without quotation marks ([optional](#the-quran-quote-detector)) |
| **Hadith researcher** | |
| `search_hadith` | Search hadith and their explanations |
| `find_phrase` | Find exact wording |
| `get_hadith` | Word meanings and benefits of one record |
| `browse_categories`, `search_category` | Walk HadeethEnc's categories and search inside one |
| `identify_quote` | Recognise a quoted hadith with [hadith-detector](https://pypi.org/project/hadith-detector/) |

- The quote detectors only decide what to search. Their own texts and book references are never
  shown, and a quotation that no stored record holds adds nothing.
- Your `--category` and `--grade` filters are applied in code to every hadith tool.
- **Order of hadith:** صحيح first, then حسن, then the rest, then ضعيف. Within a group the
  researcher's order of relevance holds. The group is read from the published grade only to sort;
  the grade is always shown as published.
- **Same narration:** when records share the same quoted text, only the best graded one is listed.
  Records are never merged or changed.

### Limits on the researchers

Enforced in code, and changed in `.env` (see [.env.example](.env.example)). The defaults are
those of `medium` effort:

| Setting | Default | Limits |
|---|---|---|
| `SANAD_PLAN_MAX_QUERIES` | 3 | First searches per source, your question included |
| `SANAD_MAX_TOOL_CALLS` | 4 | Tools each researcher may then run |
| `SANAD_RESEARCH_TOKEN_BUDGET` | 40000 | Chat tokens for both researchers, split between them |

A researcher at a limit may only submit. One whose reply stays invalid after one retry has failed.

### The reviewer

The researchers each see one source, so nothing else could notice that an ayah was found and the
hadith that explains it was not, or the reverse. The reviewer reads both picks for that.

- A follow-up is kept only if its source is one you allowed (`--source`), it has a query and a
  reason, and that source has not searched it already. Anything else is dropped; if nothing is left,
  nothing more is searched.
- It does not run after a ruling was requested, or when every researcher failed.
- A reviewer that fails (an API error, or two replies that are not a review) leaves the first
  round's results as they are. The answer still comes back.
- Records the follow-ups find join the first round's, never replace them. The same narration is
  kept once, best graded.
- `result.review` says what it decided, and `ask` prints the follow-ups. Their queries are search
  input and are never part of the answer.

| Setting | Default | Limits |
|---|---|---|
| `SANAD_REVIEW_ENABLED` | true | Turns the reviewer off |
| `SANAD_REVIEW_MODEL` | unset | Its chat model. Unset uses `SANAD_CHAT_MODEL`; set it to use a stronger reasoning model for review only |
| `SANAD_REVIEW_MAX_ROUNDS` | 1 | Times it may send researchers back. 0 turns it off |
| `SANAD_REVIEW_MAX_FOLLOWUPS` | 2 | Searches it may ask for in one round, across both sources |
| `SANAD_REVIEW_TOKEN_BUDGET` | 20000 | Chat tokens for the follow-up researchers, split between them |

### The Quran quote detector

The Quran researcher's `identify_quote` uses
[quran-detector](https://pypi.org/project/quran-detector/), which is optional:

```bash
uv sync --extra quran-detect     # or: pip install "sanad-agentic-rag[quran-detect]"
```

**License:** quran-detector is MIT, but it depends on `python-Levenshtein`, which is
GPL-2.0-or-later. If you distribute your software with it, check what that requires of you. Without
the extra, everything else works and the Quran researcher has no quote tool.

### Settings

Two groups of settings are needed, both in `.env`:

- **Router:** `SANAD_ROUTER_API_KEY`, and `SANAD_ROUTER_BASE_URL` and `SANAD_ROUTER_MODEL`. It is a
  [TypeSafe System One](https://docs.typesafe.ai) model (Jev), which answers a typed question and
  cannot write text. The defaults are TypeSafe's own API and `jev-latest`; a provider that serves
  Jev at `POST {base}/systemone` also works. **Jev is required** to ask a free-text question.
- **Chat:** `SANAD_CHAT_API_KEY`. The default is `gpt-6-luna` on OpenAI. Any OpenAI-compatible Chat
  Completions API works if it supports a strict JSON schema **and tool calls**, through
  `SANAD_CHAT_BASE_URL` and `SANAD_CHAT_MODEL`. `ask --probe` checks both.

The router, chat and embedding settings are separate, so each may use a different provider.

```bash
uv run sanad-agentic-rag ask --probe                  # tiny calls to the chat model and to the router
uv run sanad-agentic-rag ask "كيف يتوضأ المسلم؟"
uv run sanad-agentic-rag ask "الصيام" --source hadith   # takes the same filters as search
```

```python
from sanad_agentic_rag.graph.answerer import answer

result = answer("كيف يتوضأ المسلم؟")
result.status  # see below
result.route, result.route_confidence  # what the router decided, and how sure it was
result.ayat, result.hadith  # the selected records; hadith are ordered by grade, then relevance
result.message  # a fixed Arabic message, or None
result.plan, result.tool_calls  # what was searched first, and the tools the researchers ran
result.review  # what the reviewer decided and the follow-ups it asked for, or None
```

| Status | Meaning |
|---|---|
| `answered` | At least one researcher found relevant records, and those are listed. For a general ruling, `message` holds the note |
| `insufficient_evidence` | Not enough in what was found. Nothing is listed |
| `ruling_requested` | A ruling was asked for. None is given and no texts are listed |
| `out_of_scope`, `writing_requested`, `distress`, `greeting`, `injection` | The router's other routes, each with its fixed message and no texts |
| `failed` | A researcher failed and no other found an answer; unreviewed search results are listed only if all failed. Or the router's reply was not a route, and nothing was searched |

- **Your question is sent to the router and chat providers, and the texts found for it to the chat
  provider.** Searches written by the models are sent to the embedding provider. All may charge.
- **Slower and dearer than one search:** in [the evaluation](eval/answers_report.md) a searched
  question took 13 seconds at the median and about 14,600 chat tokens. About one in five was followed
  up by the reviewer, and those took about twice as long. The first hadith quote check in a process
  adds about 9 seconds while the detector loads.
- **LangSmith:** the steps run on LangGraph. If LangSmith tracing is switched on in your environment
  (`LANGSMITH_TRACING`), questions and found texts are sent there too.
- A reference or an exact phrase is returned directly, without calling any model.
- **One question at a time.** There are no follow-ups and nothing is stored between questions.
- **Limits:** the router and the models are judgements and can be wrong. A distress or ruling
  message can be missed, and an ordinary question can be refused, in particular a personal
  situation phrased as a question. The `injection` route is a first layer, not full protection:
  a cleverly worded attempt can pass. The status is not a ruling or a guarantee.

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

![The demo page while a question is being researched: a timeline shows the router, the planner's searches and the two researchers at work.](docs/demo.png)

Ask a question and watch the router, the planner, the researchers and the reviewer work, then read
the records: Uthmani ayat, tafsir, and hadith with their grade, attribution and reference. **Compare
with** runs the same question at a second effort level, side by side, with time and tokens. The page
is one file with no build step, loads nothing from elsewhere, and shows every text as text.

The Uthmani text is in the King Fahd Complex Hafs encoding, which writes the mushaf's open
tanween with code points that ordinary fonts draw as other marks. The page therefore ships its own
font, **Sanad Quran**: Scheherazade New with those three code points pointed at the right shapes
([how it is built](src/sanad_agentic_rag/serve/fonts/build.py)). The text itself is untouched. If you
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

**Measured, and not.** [eval/guard_report.md](eval/guard_report.md) holds the numbers, a mapping to
the OWASP LLM risks and what is left open. In short: on our 40 Arabic attacks the router stops 37
and Horizon 31; the two together miss two, which only code can defend. The sets are small, written
by us, and the router's score is likely flattering. Nothing here is a guarantee.

## Evaluating answers

```bash
uv run sanad-agentic-rag eval-routes          # estimate calls and tokens; sends nothing
uv run sanad-agentic-rag eval-routes --run    # check the router and write the report
uv run sanad-agentic-rag eval-answers         # estimate calls and tokens; sends nothing
uv run sanad-agentic-rag eval-answers --run   # ask every kept question and write the report
uv run sanad-agentic-rag eval-answers --effort minimal low medium --run   # compares the levels
```

- **Overview:** [eval/README.md](eval/README.md) ties the reports together and says what each does
  not show.
- **Router:** [eval/routes_report.md](eval/routes_report.md) checks the router on 67 labelled cases
  ([eval/routes.jsonl](eval/routes.jsonl), 20 of them held out while its prompt was last changed)
  and on every question of the retrieval test set. It is a
  safety check: it counts misses of distress, injection and personal-ruling messages, and answerable
  questions that were refused. The labels are our policy in examples, and the route descriptions
  were adjusted twice after runs, so the held-out cases are no longer unseen and the numbers are a
  smoke test.
- **Answers:** [eval/answers_report.md](eval/answers_report.md) is a single run on a small set, and
  the prompt was written after seeing the unanswerable questions, so treat it as a smoke test too.
  The router refused 5 of the 82 answerable questions in it, which counts against the totals. Run to
  run, the models do not answer identically, so differences of a few questions are within noise.
- Vectors of the test questions are cached; router and chat calls are paid for on every run.

## Comparing search setups

```bash
uv run sanad-agentic-rag index --benchmark   # the comparison indexes, every configured model
uv run sanad-agentic-rag benchmark
```

The OpenSearch tests run when `SANAD_TEST_OPENSEARCH_URL` is set, as it is in CI.

## Attribution

- Quran text (Uthmani) and al-Muyassar tafsir: **Source: QuranEnc.com**
- Hadith: **Source: HadeethEnc.com**
- Modern-spelling Quran text: **[Tanzil Project](https://tanzil.net)**, Creative Commons
  Attribution 3.0. The text may not be changed. Its copyright notice is stored in the database
  next to the text, and updates are listed at [tanzil.net/updates](https://tanzil.net/updates/).

The demo page's font is a modified version of
[Scheherazade New](https://software.sil.org/scheherazade/) by SIL Global, under the
[SIL Open Font License 1.1](src/sanad_agentic_rag/serve/fonts/OFL.txt).

## Development

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ruff check .
uv run ruff format .
uv run pytest
```

Long commands are collected in a [justfile](justfile). Install [just](https://just.systems) once
(`winget install Casey.Just`), then `just` lists them: `just check`, `just up`, `just ask "..."`.
Its recipes also set `LANGSMITH_TRACING=false`.

### Seeing the graph

[LangGraph Studio](https://docs.langchain.com/oss/python/langgraph/studio) draws the graph and
steps through a question node by node. It reads [langgraph.json](langgraph.json).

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

### The diagram

[docs/flow.gif](docs/flow.gif) is drawn by [docs/diagram.py](docs/diagram.py). After changing the
flow, run `uv run docs/diagram.py` (it uses an installed Edge, or `--browser chrome`).

## License

The code is licensed under [Apache-2.0](LICENSE). Source data is not part of this repository and
remains under its publishers' own terms.

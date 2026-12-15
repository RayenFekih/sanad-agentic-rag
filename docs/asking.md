# Asking

How a question becomes evidence: the router, effort levels, researchers and reviewer. Part of the [sanad-agentic-rag README](../README.md).

## Asking

`ask` runs the flow shown [above](../README.md#how-a-question-is-answered). No model writes any part of the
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

One run of each other level on the 95 test questions ([what it does and does not show](../eval/README.md)):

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

Enforced in code, and changed in `.env` (see [.env.example](../.env.example)). The defaults are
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
- **Slower and dearer than one search:** in [the evaluation](../eval/answers_report.md) a searched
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

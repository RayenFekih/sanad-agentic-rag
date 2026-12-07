# sanad-agentic-rag

An open-source agentic RAG over Islamic sources, built so that other projects can reuse it for
grounded, referenced retrieval and answers. The agentic design is there to improve accuracy and
reliability on sensitive material.

> **Status:** early. You can load the sources, search them, and ask a question to have a model pick
> the relevant evidence. No model-written answers: every text comes from the stored sources.

## Scope of the first version

- **Content:** the Quran, tafsir and hadith. Fiqh comes later.
- **Sources:** [QuranEnc.com](https://quranenc.com), [Tanzil](https://tanzil.net) and
  [HadeethEnc.com](https://hadeethenc.com). HadeethEnc is a curated selection, not the complete
  hadith collections.
- **Language:** Arabic first.
- **Consumption:** a Python library, with REST and MCP layers later.

## Principles

- **Not a mufti.** It reports evidence and attributed positions. It does not issue rulings, and its
  output is not a fatwa. Take personal questions to a qualified scholar.
- **Source text is never rewritten.** Quotations come from the stored source, not from a language
  model.
- **Every claim needs a reference.** When the evidence is not enough, the answer should say so.
- **Gradings are reported, never inferred.** A missing grade is shown as missing.

These are design goals. So far there is storage, search and evidence selection: results carry the
stored text as published, and a model only chooses among them.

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
docker compose up -d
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

`ask` searches, then has a chat model pick which results are relevant. The model returns only a
status and short labels such as `A2` or `H1`; the program reads the chosen records from the
database. A label that was not offered is rejected.

Set `SANAD_CHAT_API_KEY` in `.env`. The default is `gpt-6-luna` on OpenAI. Any OpenAI-compatible
Chat Completions API that supports a strict JSON schema works, through `SANAD_CHAT_BASE_URL` and
`SANAD_CHAT_MODEL`. The chat and embedding settings are separate, so they may use different
providers.

```bash
uv run sanad-agentic-rag ask --probe                  # one tiny call to check the model
uv run sanad-agentic-rag ask "كيف يتوضأ المسلم؟"
uv run sanad-agentic-rag ask "الصيام" --source hadith   # takes the same filters as search
```

```python
from sanad_agentic_rag.answer.graph import answer

result = answer("كيف يتوضأ المسلم؟")
result.status  # see below
result.ayat, result.hadith  # the selected records, most relevant first in each list
result.message  # a fixed Arabic message, or None
```

| Status | Meaning |
|---|---|
| `answered` | The listed records were judged relevant and sufficient |
| `insufficient_evidence` | Not enough in what was found, or outside the sources. Nothing is listed |
| `ruling_requested` | A ruling was asked for. None is given; related records may be listed |
| `failed` | The model's reply stayed invalid after one retry. Unreviewed search results are listed |

- **Your question and the texts found for it are sent to the chat provider**, which may charge.
- **LangSmith:** the answering steps run on LangGraph. If LangSmith tracing is switched on in your
  environment (`LANGSMITH_TRACING`), questions and found texts are sent there too.
- A reference or an exact phrase is returned directly, without calling the model.
- **Limits:** the model can pick a record that does not answer the question, miss a better one, or
  misread what kind of question it is. The status is not a ruling or a guarantee.

## Evaluating answers

```bash
uv run sanad-agentic-rag eval-answers         # estimate calls and tokens; sends nothing
uv run sanad-agentic-rag eval-answers --run   # ask every kept question and write the report
```

The last run is in [eval/answers_report.md](eval/answers_report.md). It is a single run on a small
set, and the prompt was written after seeing the unanswerable questions, so treat it as a smoke
test rather than an accuracy figure. Vectors of the test questions are cached; chat calls are paid
for on every run.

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

## Development

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ruff check .
uv run ruff format .
uv run pytest
```

## License

The code is licensed under [Apache-2.0](LICENSE). Source data is not part of this repository and
remains under its publishers' own terms.

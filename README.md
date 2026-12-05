# sanad-agentic-rag

An open-source agentic RAG over Islamic sources, built so that other projects can reuse it for
grounded, referenced retrieval and answers. The agentic design is there to improve accuracy and
reliability on sensitive material.

> **Status:** early. Source files can be loaded into a local database. There is no search yet.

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
- **Source text is never rewritten.** Quotations are to come from the stored source, not from a
  language model.
- **Every claim needs a reference.** When the evidence is not enough, the answer should say so.
- **Gradings are reported, never inferred.** A missing grade is shown as missing.

These are design goals. So far only the storage side exists: source text is stored as published.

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
uv run sanad-agentic-rag index --probe   # one long document per model, no indexing
uv run sanad-agentic-rag index           # embed what is missing, then build the indexes
uv run sanad-agentic-rag index --load    # rebuild the indexes from the cache, no API calls
```

Vectors are cached in `data/embeddings.db`, so a text is paid for once. Two indexes are built, one
per way of preparing the Quran documents, to be compared. There is no search command yet.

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

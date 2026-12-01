# sanad-agentic-rag

An agentic RAG over Islamic sources, reusable by other projects for grounded, referenced
retrieval and answers. The adjective belongs to the sources: never call it an "Islamic RAG".

## Working agreements

- **Ask before any design decision.** Give options, trade-offs and a recommendation, then wait.
- Work milestone by milestone, and explain each component as it is built.
- Never run git or GitHub commands that change or publish anything. Hand over the commands.
- Commit messages use subtle engineering humour, never jokes about religion.

## Source text rules

- Store source text exactly as parsed: no trimming, Unicode re-normalization or filling blanks.
- Uthmani text is for display only. Tanzil modern spelling is for matching only, never display.
- Matching copies are separate fields built by our code, never displayed.
- Report gradings and attributions as written. A missing value stays missing.
- Never split or merge a source record.
- Never commit source data (`data/` and `notebooks/` are git-ignored). Test fixtures use
  ordinary non-religious Arabic sentences, never invented scripture or hadith.

## Commands

```bash
uv sync
uv run ruff check .
uv run ruff format .
uv run pytest
```

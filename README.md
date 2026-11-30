# sanad-agentic-rag

An open-source agentic RAG over Islamic sources, built so that other projects can reuse it for
grounded, referenced retrieval and answers. The agentic design is there to improve accuracy and
reliability on sensitive material.

> **Status:** project setup. Nothing is usable yet.

## Scope of the first version

- **Content:** the Quran, tafsir and hadith. Fiqh comes later.
- **Planned sources:** [QuranEnc.com](https://quranenc.com) and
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

These are design goals. None of them is implemented yet.

## Development

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ruff check .
uv run ruff format .
```

## License

The code is licensed under [Apache-2.0](LICENSE). Source data is not part of this repository and
remains under its publishers' own terms.

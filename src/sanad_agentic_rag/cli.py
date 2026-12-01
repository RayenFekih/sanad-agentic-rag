"""Command line: `sanad-agentic-rag ingest <dataset> --file <path>`."""

import argparse
import hashlib
import sqlite3
import sys
from pathlib import Path

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.ingest import hadeethenc, quranenc, tanzil
from sanad_agentic_rag.ingest.validate import validate_hadith, validate_quran
from sanad_agentic_rag.models import Dataset, SourceStamp
from sanad_agentic_rag.store import Store

_QURAN = (Dataset.QURAN_UTHMANI, Dataset.QURAN_SIMPLE, Dataset.TAFSIR_MUYASSAR)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sanad-agentic-rag")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="load a downloaded source file into the database")
    datasets = ingest.add_subparsers(dest="dataset", required=True)
    for dataset in Dataset:
        sub = datasets.add_parser(dataset.value)
        sub.add_argument("--file", type=Path, required=True, help="the downloaded file")
        sub.add_argument(
            "--version",
            required=dataset is not Dataset.QURAN_SIMPLE,
            help="version shown by the publisher, or 'unknown'"
            + (" (default: read from the file)" if dataset is Dataset.QURAN_SIMPLE else ""),
        )
        sub.add_argument(
            "--retrieved", required=True, help="download date YYYY-MM-DD, or 'unknown'"
        )
        sub.add_argument("--db", type=Path, help="default: SANAD_DATABASE_PATH or data/sanad.db")
    return parser


def ingest(
    dataset: Dataset,
    file: Path,
    version: str | None,
    retrieved: str,
    db: Path,
) -> tuple[str, list[str]]:
    """Parse, validate and store one file. Nothing is replaced unless every step passes."""
    if not file.is_file():
        raise ValueError(f"no such file: {file}")
    sha256 = hashlib.sha256(file.read_bytes()).hexdigest()
    notice = None
    if dataset is Dataset.QURAN_UTHMANI:
        records = quranenc.parse_uthmani(file)
    elif dataset is Dataset.TAFSIR_MUYASSAR:
        records = quranenc.parse_muyassar(file)
    elif dataset is Dataset.QURAN_SIMPLE:
        parsed = tanzil.parse_simple(file)
        if version not in (None, parsed.version):
            raise ValueError(f"--version {version} but the file says {parsed.version}")
        records, version, notice = parsed.ayat, parsed.version, parsed.notice
    else:
        records = hadeethenc.parse(file)

    stamp = SourceStamp(
        dataset=dataset, version=version, retrieved=retrieved, sha256=sha256, notice=notice
    )
    with Store(db) as store:
        if dataset in _QURAN:
            others = {
                other.value: keys
                for other in _QURAN
                if other is not dataset and (keys := store.quran_keys(other))
            }
            warnings = validate_quran(records, others)
            store.write_quran(records, stamp)
            summary = f"{len(records)} ayat"
        else:
            warnings = validate_hadith(records)
            store.write_hadith(records, stamp)
            summary = f"{len(records.hadiths)} hadith, {len(records.categories)} categories"
    return summary, warnings


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        db = args.db or Settings().database_path
        summary, warnings = ingest(
            Dataset(args.dataset), args.file, args.version, args.retrieved, db
        )
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"ingest failed, stored data unchanged: {error}", file=sys.stderr)
        return 1
    for warning in warnings:
        print(f"warning: {warning}")
    print(f"stored {args.dataset}: {summary} in {db}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

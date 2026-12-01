"""Tanzil modern-spelling Quran text, distributed as a MySQL dump."""

import re
from pathlib import Path

from sanad_agentic_rag.models import Record, SimpleAyah
from sanad_agentic_rag.normalize import ayah_matching_copy

# (index, sura, aya, 'text') followed by `,` or `;`. Quotes and backslashes in the text are
# rejected rather than unescaped by guesswork; the Quran text contains neither.
_ROW = re.compile(r"\((\d+), (\d+), (\d+), '([^'\\]*)'\)[,;]")
_VERSION = re.compile(r"Tanzil Quran Text \([^)]*, Version ([\d.]+)\)")


class TanzilFile(Record):
    ayat: list[SimpleAyah]
    version: str
    notice: str
    """The copyright block, which Tanzil requires to be kept with the text."""


def parse_simple(path: Path) -> TanzilFile:
    lines = path.read_text(encoding="utf-8-sig").split("\n")

    ayat = []
    for number, line in enumerate(lines, start=1):
        if not line.startswith("("):
            continue
        match = _ROW.fullmatch(line.rstrip())
        if not match:
            raise ValueError(f"line {number}: unreadable row")
        _, sura, aya, text = match.groups()
        ayat.append(
            SimpleAyah(
                sura=int(sura),
                aya=int(aya),
                text=text,
                matching_text=ayah_matching_copy(int(sura), int(aya), text),
            )
        )

    notice_lines = []
    for line in lines:
        if line.startswith("#"):
            notice_lines.append(line.rstrip())
        elif notice_lines and line.strip():
            break
    notice = "\n".join(notice_lines)

    version = _VERSION.search(notice)
    if not version:
        raise ValueError("no Tanzil copyright block with a version found")
    return TanzilFile(ayat=ayat, version=version[1], notice=notice)

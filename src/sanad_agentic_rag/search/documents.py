"""What gets embedded. Built from the store; only cleaned copies, never displayed.

A Quran document is one tafsir passage with every ayah that shares it, either the passage alone or
the ayat followed by the passage. A hadith document is title, text and explanation, split into
parts when long. Each part repeats the title.
"""

import re
from collections.abc import Callable, Iterator
from functools import cache

import tiktoken

from sanad_agentic_rag.models import Hadith, Record
from sanad_agentic_rag.normalize import embedding_copy, without_basmala
from sanad_agentic_rag.store import Store

HADITH_TOKEN_LIMIT = 1000
_SENTENCE_END = re.compile(r"(?<=[.!?\u061f])\s+")

Count = Callable[[str], int]


class Document(Record):
    id: str
    record_ids: list[str]
    """`quran:sura:aya` for every ayah of the passage, or one `hadith:id`."""
    text: str


@cache
def _encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    """OpenAI's count. Used for splitting with every model, so all get identical parts."""
    return len(_encoding().encode(text, disallowed_special=()))


def quran_documents(store: Store, *, with_ayat: bool) -> Iterator[Document]:
    passages: dict[str, list[tuple[int, int]]] = {}
    for tafsir in store.iter_tafsir():
        passages.setdefault(tafsir.text, []).append((tafsir.sura, tafsir.aya))

    for passage, keys in passages.items():
        ids = [f"quran:{sura}:{aya}" for sura, aya in keys]
        text = passage_text(store, keys, passage, with_ayat=with_ayat)
        yield Document(id=ids[0], record_ids=ids, text=text)


def passage_text(store: Store, keys: list[tuple[int, int]], tafsir: str, *, with_ayat: bool) -> str:
    """The cleaned copy of a tafsir passage, optionally after its ayat in modern spelling."""
    parts = []
    if with_ayat:
        for sura, aya in keys:
            ayah = store.get_ayah(sura, aya)
            if not ayah or not ayah.simple:
                raise ValueError(f"{sura}:{aya} has no modern-spelling text; ingest quran-simple")
            parts.append(without_basmala(sura, aya, ayah.simple))
    return embedding_copy(" ".join([*parts, tafsir]))


def _pieces(body: str, fits: Callable[[str], bool]) -> Iterator[str]:
    """Whole lines where they fit, else whole sentences, else words."""
    for line in body.split("\n"):
        line = embedding_copy(line)
        if not line:
            continue
        if fits(line):
            yield line
            continue
        for sentence in _SENTENCE_END.split(line):
            if fits(sentence):
                yield sentence
            else:
                yield from sentence.split()


def hadith_parts(hadith: Hadith, count: Count, limit: int = HADITH_TOKEN_LIMIT) -> list[str]:
    title = embedding_copy(hadith.title)

    def fits(body: str) -> bool:
        return count(f"{title} {body}") <= limit

    parts: list[str] = []
    current = ""
    for piece in _pieces(f"{hadith.text}\n{hadith.explanation or ''}", fits):
        joined = f"{current} {piece}" if current else piece
        if current and not fits(joined):
            parts.append(current)
            current = piece
        else:
            current = joined
    parts.append(current)
    return [f"{title} {part}".strip() for part in parts]


def hadith_documents(store: Store, count: Count = count_tokens) -> Iterator[Document]:
    for hadith in store.iter_hadith():
        record_id = f"hadith:{hadith.id}"
        for number, text in enumerate(hadith_parts(hadith, count), start=1):
            yield Document(id=f"{record_id}#{number}", record_ids=[record_id], text=text)

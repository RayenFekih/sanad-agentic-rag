"""Embedding cost, the API client and the vector cache.

Vectors are cached by endpoint, model, requested dimensions and input text, and saved after every
request, so nothing is paid for twice and an interrupted run resumes where it stopped.
"""

import hashlib
import math
import sqlite3
import threading
from array import array
from collections.abc import Callable, Iterator
from pathlib import Path

from openai import OpenAI

from sanad_agentic_rag.models import Record
from sanad_agentic_rag.search.documents import Count, Document, count_tokens

# US dollars per million tokens: provider list prices read from third parties.
LIST_PRICES = {"text-embedding-3-large": 0.13, "BAAI/bge-m3": 0.01}
MODEL_TOKEN_LIMIT = 8191
BATCH_TOKENS = 100_000
# No dimensions are requested, so each model returns its own default size.
DEFAULT_DIMENSIONS = 0

Send = Callable[[str, list[str]], tuple[list[list[float]], int]]
"""Takes a model and texts; returns one vector per text and the billed tokens."""


class Estimate(Record):
    documents: int
    tokens: int
    longest: int


def estimate(documents: list[Document], count: Count = count_tokens) -> Estimate:
    """Identical texts are counted once, as they are only embedded once."""
    sizes = [count(text) for text in {document.text for document in documents}]
    return Estimate(documents=len(sizes), tokens=sum(sizes), longest=max(sizes, default=0))


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class VectorCache:
    """Safe to use from several threads: each thread gets its own connection."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._local = threading.local()
        self._connections: list[sqlite3.Connection] = []
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS vectors (endpoint TEXT, model TEXT, dimensions INTEGER, "
            "input_sha256 TEXT, vector BLOB NOT NULL, "
            "PRIMARY KEY (endpoint, model, dimensions, input_sha256))"
        )

    def __enter__(self) -> "VectorCache":
        return self

    def __exit__(self, *exc: object) -> None:
        for db in self._connections:
            db.close()

    @property
    def _db(self) -> sqlite3.Connection:
        if not hasattr(self._local, "db"):
            # Only `__exit__` touches a connection from another thread.
            self._local.db = sqlite3.connect(self._path, check_same_thread=False)
            self._connections.append(self._local.db)
        return self._local.db

    def get(self, endpoint: str, model: str, text: str) -> list[float] | None:
        row = self._db.execute(
            "SELECT vector FROM vectors WHERE endpoint = ? AND model = ? AND dimensions = ? "
            "AND input_sha256 = ?",
            (endpoint, model, DEFAULT_DIMENSIONS, _hash(text)),
        ).fetchone()
        return array("f", row[0]).tolist() if row else None

    def put(self, endpoint: str, model: str, texts: list[str], vectors: list[list[float]]) -> None:
        with self._db:
            self._db.executemany(
                "INSERT OR REPLACE INTO vectors VALUES (?, ?, ?, ?, ?)",
                [
                    (endpoint, model, DEFAULT_DIMENSIONS, _hash(text), array("f", v).tobytes())
                    for text, v in zip(texts, vectors, strict=True)
                ],
            )


def openai_send(base_url: str, api_key: str) -> Send:
    client = OpenAI(base_url=base_url, api_key=api_key, max_retries=5, timeout=120)

    def send(model: str, texts: list[str]) -> tuple[list[list[float]], int]:
        response = client.embeddings.create(model=model, input=texts, encoding_format="float")
        data = sorted(response.data, key=lambda item: item.index)
        if [item.index for item in data] != list(range(len(texts))):
            raise ValueError(f"{model} returned {len(data)} vectors for {len(texts)} texts")
        used = response.usage.total_tokens if response.usage else 0
        return [item.embedding for item in data], used

    return send


def cached_send(cache: VectorCache, endpoint: str, send: Send) -> Send:
    """A `Send` that pays only for texts the cache does not hold. For repeated evaluations."""

    def cached(model: str, texts: list[str]) -> tuple[list[list[float]], int]:
        _, billed = embed(texts, model, endpoint, cache, send)
        return [cache.get(endpoint, model, text) for text in texts], billed

    return cached


def _batches(texts: list[str], count: Count, size_limit: int) -> Iterator[list[str]]:
    batch: list[str] = []
    tokens = 0
    for text in texts:
        size = count(text)
        if batch and (len(batch) == size_limit or tokens + size > BATCH_TOKENS):
            yield batch
            batch, tokens = [], 0
        batch.append(text)
        tokens += size
    if batch:
        yield batch


def embed(
    texts: list[str],
    model: str,
    endpoint: str,
    cache: VectorCache,
    send: Send,
    count: Count = count_tokens,
    progress: Callable[[int, int], None] = lambda done, total: None,
    batch_size: int = 64,
) -> tuple[int, int]:
    """Cache a vector for every text. Returns how many were sent and the tokens billed."""
    missing = [t for t in dict.fromkeys(texts) if cache.get(endpoint, model, t) is None]
    done = billed = 0
    for batch in _batches(missing, count, batch_size):
        vectors, used = send(model, batch)
        sizes = {len(v) for v in vectors}
        if len(sizes) != 1 or not all(math.isfinite(x) for v in vectors for x in v):
            raise ValueError(f"{model} returned malformed vectors")
        cache.put(endpoint, model, batch, vectors)
        done += len(batch)
        billed += used
        progress(done, len(missing))
    return done, billed

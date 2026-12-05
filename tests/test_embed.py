from pathlib import Path

import pytest

from sanad_agentic_rag.search.embed import VectorCache, embed


def words(text: str) -> int:
    return len(text.split())


def test_nothing_is_paid_for_twice(tmp_path: Path):
    sent: list[list[str]] = []

    def send(model, texts):
        sent.append(texts)
        return [[0.5, float(len(t))] for t in texts], len(texts)

    path = tmp_path / "cache.db"
    with VectorCache(path) as cache:
        assert embed(["أ", "ب ب", "أ"], "m", "e", cache, send, words) == (2, 2)
    with VectorCache(path) as cache:
        assert embed(["أ", "ب ب", "ج"], "m", "e", cache, send, words) == (1, 1)
        assert cache.get("e", "m", "ب ب") == [0.5, 3.0]
        assert cache.get("other", "m", "أ") is None
        assert cache.get("e", "other", "أ") is None
    assert sent == [["أ", "ب ب"], ["ج"]]


def test_malformed_vectors_are_not_cached(tmp_path: Path):
    with VectorCache(tmp_path / "cache.db") as cache:
        with pytest.raises(ValueError):
            embed(["أ"], "m", "e", cache, lambda m, t: ([[float("nan")]], 0), words)
        assert cache.get("e", "m", "أ") is None

"""Querying an index and combining rankings. Shared by search and the benchmark.

What is ranked is a "unit": a tafsir passage (named by its first ayah) or a hadith (ranked by its
best part).
"""

from collections.abc import Iterable

from opensearchpy import OpenSearch

from sanad_agentic_rag.normalize import matching_copy
from sanad_agentic_rag.search.index import vector_field

HITS = 200
DEPTH = 100

Ranking = list[tuple[str, float]]
"""Units with their scores, best first."""


def collapse(hits: Iterable[tuple[str, float]]) -> Ranking:
    """Keep each unit once, at its best part."""
    best: dict[str, float] = {}
    for unit, score in hits:
        best.setdefault(unit, score)
    return list(best.items())[:DEPTH]


def ordered(scores: dict[str, float]) -> Ranking:
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:DEPTH]


def weighted(first: Ranking, second: Ranking) -> Ranking:
    """Each list rescaled to 0-1, then averaged. A unit missing from a list gets 0 from it."""
    scores: dict[str, float] = {}
    for ranking in (first, second):
        if not ranking:
            continue
        high, low = ranking[0][1], ranking[-1][1]
        for unit, score in ranking:
            share = (score - low) / (high - low) if high > low else 1.0
            scores[unit] = scores.get(unit, 0) + share / 2
    return ordered(scores)


def search_index(
    client: OpenSearch, index: str, kind: str, query: dict, filters: list[dict] | None = None
) -> Ranking:
    """One ranking of one source type. Filters apply before ranking."""
    only = [{"term": {"type": kind}}, *(filters or [])]
    if "script" in query:
        body = {"script_score": {"query": {"bool": {"filter": only}}, **query}}
    else:
        body = {"bool": {"must": [query], "filter": only}}
    response = client.search(
        index=index, body={"size": HITS, "query": body, "_source": ["record_ids"]}
    )
    return collapse(
        (hit["_source"]["record_ids"][0], hit["_score"]) for hit in response["hits"]["hits"]
    )


def keyword_query(field: str, question: str) -> dict:
    return {"match": {field: matching_copy(question)}}


def vector_query(model: str, vector: list[float]) -> dict:
    params = {"field": vector_field(model), "query_value": vector, "space_type": "cosinesimil"}
    return {"script": {"lang": "knn", "source": "knn_score", "params": params}}

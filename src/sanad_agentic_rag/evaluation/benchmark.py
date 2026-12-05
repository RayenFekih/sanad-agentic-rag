"""Score search setups against the reviewed test set.

Ayat and hadith are searched and scored as separate lists, as search returns them. A list counts
for a question only when the question has a relevant record of that type. What is ranked is a
"unit": a tafsir passage (named by its first ayah) or a hadith (ranked by its best part).
"""

import json
import math
from collections.abc import Callable, Iterable
from pathlib import Path
from statistics import mean

from opensearchpy import OpenSearch

from sanad_agentic_rag.normalize import matching_copy
from sanad_agentic_rag.search.index import KEYWORD_FIELDS, VARIANTS, index_name, vector_field

TYPES = ("quran", "hadith")
METRICS = ("recall@5", "recall@10", "mrr@10", "ndcg@10")
LEVELS = ("direct", "paraphrase", "both", "multi")
HITS = 200
DEPTH = 100
RRF_K = 60
POOL_DEPTH = 5

Ranking = list[tuple[str, float]]
"""Units with their scores, best first."""


def collapse(hits: Iterable[tuple[str, float]]) -> Ranking:
    """Keep each unit once, at its best part."""
    best: dict[str, float] = {}
    for unit, score in hits:
        best.setdefault(unit, score)
    return list(best.items())[:DEPTH]


def _ordered(scores: dict[str, float]) -> Ranking:
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:DEPTH]


def rank_fusion(first: Ranking, second: Ranking) -> Ranking:
    scores: dict[str, float] = {}
    for ranking in (first, second):
        for rank, (unit, _) in enumerate(ranking, start=1):
            scores[unit] = scores.get(unit, 0) + 1 / (RRF_K + rank)
    return _ordered(scores)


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
    return _ordered(scores)


def score(units: list[str], relevant: set[str]) -> dict[str, float]:
    found = [unit in relevant for unit in units[:10]]
    gain = sum(1 / math.log2(rank + 2) for rank, hit in enumerate(found) if hit)
    ideal = sum(1 / math.log2(rank + 2) for rank in range(min(len(relevant), 10)))
    return {
        "recall@5": sum(found[:5]) / len(relevant),
        "recall@10": sum(found) / len(relevant),
        "mrr@10": next((1 / rank for rank, hit in enumerate(found, start=1) if hit), 0.0),
        "ndcg@10": gain / ideal,
    }


def load_test_set(
    questions: Path, judgments: Path, unit_of: Callable[[str], str]
) -> tuple[list[dict], dict[str, set[str]], dict[str, set[str]]]:
    """Kept questions, their relevant units, and every unit already judged."""

    def rows(path: Path) -> list[dict]:
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]

    kept = [q for q in rows(questions) if q["status"] == "kept"]
    relevant: dict[str, set[str]] = {q["id"]: set() for q in kept}
    judged: dict[str, set[str]] = {q["id"]: set() for q in kept}
    for row in rows(judgments):
        if row["question_id"] in judged and row["doc"]:
            unit = unit_of(row["doc"])
            if row["verdict"] != "skip":
                judged[row["question_id"]].add(unit)
            if row["verdict"] == "relevant":
                relevant[row["question_id"]].add(unit)
    return kept, relevant, judged


def search(client: OpenSearch, index: str, kind: str, query: dict) -> Ranking:
    only = [{"term": {"type": kind}}]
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


Results = dict[str, dict[tuple[str, str], Ranking]]
"""Setup name, then (question id, type), to a ranking."""


def run(
    client: OpenSearch,
    questions: list[dict],
    relevant: dict[str, set[str]],
    query_vectors: dict[str, dict[str, list[float]]],
    kind_of: Callable[[str], str],
) -> Results:
    """Every keyword and vector setup, then hybrids of each variant's best keyword field."""
    results: Results = {}
    for variant in VARIANTS:
        index = index_name(variant)
        queries: dict[str, Callable[[dict], dict]] = {}
        for field in KEYWORD_FIELDS:
            queries[f"keyword {field} | {variant}"] = lambda q, f=field: keyword_query(
                f, q["question"]
            )
        for model, vectors in query_vectors.items():
            queries[f"vector {model} | {variant}"] = lambda q, m=model, v=vectors: vector_query(
                m, v[q["id"]]
            )
        for name, query in queries.items():
            results[name] = {
                (q["id"], kind): search(client, index, kind, query(q))
                for q in questions
                for kind in TYPES
            }

        keyword = best(
            {n: r for n, r in results.items() if n in queries and n.startswith("keyword")},
            questions,
            relevant,
            kind_of,
        )
        field = keyword.split()[1]
        for model in query_vectors:
            vectors = results[f"vector {model} | {variant}"]
            for method, fuse in (("rank fusion", rank_fusion), ("weighted", weighted)):
                results[f"hybrid {method} {field}+{model} | {variant}"] = {
                    key: fuse(ranking, vectors[key]) for key, ranking in results[keyword].items()
                }
    return results


def averages(
    rankings: dict[tuple[str, str], Ranking],
    questions: list[dict],
    relevant: dict[str, set[str]],
    kind_of: Callable[[str], str],
    *,
    level: str | None = None,
    kind: str | None = None,
) -> dict[str, float]:
    scores = []
    for question in questions:
        if question["level"] == "unanswerable" or level not in (None, question["level"]):
            continue
        for each in TYPES if kind is None else (kind,):
            wanted = {unit for unit in relevant[question["id"]] if kind_of(unit) == each}
            if wanted:
                units = [unit for unit, _ in rankings[question["id"], each]]
                scores.append(score(units, wanted))
    return {m: mean(s[m] for s in scores) if scores else math.nan for m in METRICS}


def best(
    results: Results,
    questions: list[dict],
    relevant: dict[str, set[str]],
    kind_of: Callable[[str], str],
) -> str:
    return max(
        results,
        key=lambda name: averages(results[name], questions, relevant, kind_of)["ndcg@10"],
    )


def pool(
    results: Results,
    setups: list[str],
    questions: list[dict],
    judged: dict[str, set[str]],
    depth: int = POOL_DEPTH,
) -> list[tuple[str, str]]:
    """Unjudged (question id, unit) pairs found in the top results of the given setups."""
    pairs = {
        (question["id"], unit)
        for question in questions
        if question["level"] != "unanswerable"
        for name in setups
        for kind in TYPES
        for unit, _ in results[name][question["id"], kind][:depth]
        if unit not in judged[question["id"]]
    }
    return sorted(pairs)


def pooled_setups(
    results: Results,
    questions: list[dict],
    relevant: dict[str, set[str]],
    kind_of: Callable[[str], str],
) -> list[str]:
    """The best keyword setup, every vector setup and the best hybrid."""

    def group(prefix: str) -> Results:
        return {name: r for name, r in results.items() if name.startswith(prefix)}

    return [
        best(group("keyword"), questions, relevant, kind_of),
        *group("vector"),
        best(group("hybrid"), questions, relevant, kind_of),
    ]


def report(
    results: Results,
    questions: list[dict],
    relevant: dict[str, set[str]],
    kind_of: Callable[[str], str],
    unjudged: int,
) -> str:
    def table(title: str, names: list[str], columns: list[tuple[str, dict]]) -> list[str]:
        header = " | ".join(label for label, _ in columns)
        lines = [f"## {title}", "", f"| Setup | {header} |", "|---" * (len(columns) + 1) + "|"]
        for name in names:
            cells = []
            for _, where in columns:
                value = averages(results[name], questions, relevant, kind_of, **where)["ndcg@10"]
                cells.append(f"{value:.3f}")
            lines.append(f"| {name.replace('|', '·')} | {' | '.join(cells)} |")
        return [*lines, ""]

    overall = {name: averages(results[name], questions, relevant, kind_of) for name in results}
    names = sorted(results, key=lambda name: -overall[name]["ndcg@10"])
    lines = ["# Retrieval benchmark", ""]
    if unjudged:
        lines += [
            f"**Preliminary: {unjudged} pooled results are not judged yet** and count as not "
            "relevant. Do not compare setups on these numbers.",
            "",
        ]
    lines += ["## Overall", "", "| Setup | " + " | ".join(METRICS) + " |", "|---" * 5 + "|"]
    lines += [
        f"| {name.replace('|', '·')} | "
        + " | ".join(f"{overall[name][metric]:.3f}" for metric in METRICS)
        + " |"
        for name in names
    ]
    lines.append("")
    lines += table("nDCG@10 by level", names, [(level, {"level": level}) for level in LEVELS])
    lines += table("nDCG@10 by source type", names, [(kind, {"kind": kind}) for kind in TYPES])

    lines += [
        "## Unanswerable questions: mean top score",
        "",
        "Recorded for deciding later when to say there is no answer. Scores of different kinds "
        "of setup are not comparable with each other.",
        "",
        "| Setup | answerable | unanswerable |",
        "|---|---|---|",
    ]
    for name in names:
        tops: dict[bool, list[float]] = {True: [], False: []}
        for question in questions:
            for kind in TYPES:
                ranking = results[name][question["id"], kind]
                if ranking:
                    tops[question["level"] != "unanswerable"].append(ranking[0][1])
        cells = " | ".join(f"{mean(tops[k]):.3f}" if tops[k] else "-" for k in (True, False))
        lines.append(f"| {name.replace('|', '·')} | {cells} |")
    return "\n".join(lines) + "\n"

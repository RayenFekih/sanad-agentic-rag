import json
import math
from pathlib import Path

from sanad_agentic_rag.evaluation.benchmark import (
    averages,
    load_test_set,
    pool,
    rank_fusion,
    score,
)
from sanad_agentic_rag.search.ranking import collapse, weighted


def test_a_long_record_counts_once_at_its_best_part():
    assert collapse([("a", 3.0), ("b", 2.0), ("a", 1.0)]) == [("a", 3.0), ("b", 2.0)]


def test_metrics():
    result = score(["x", "a", "y", "z", "w", "b"], {"a", "b"})
    assert result["recall@5"] == 0.5
    assert result["recall@10"] == 1.0
    assert result["mrr@10"] == 0.5
    ideal = 1 + 1 / math.log2(3)
    assert result["ndcg@10"] == (1 / math.log2(3) + 1 / math.log2(7)) / ideal


def test_fusion_prefers_what_both_lists_found():
    keyword = [("a", 10.0), ("b", 5.0), ("c", 0.0)]
    vector = [("b", 0.9), ("d", 0.5)]
    assert rank_fusion(keyword, vector)[0][0] == "b"
    assert weighted(keyword, vector)[:2] == [("b", 0.75), ("a", 0.5)]
    assert weighted([], vector)[0] == ("b", 0.5)


def test_lists_are_scored_separately_and_judged_results_leave_the_pool(tmp_path: Path):
    questions, judgments = tmp_path / "q.jsonl", tmp_path / "j.jsonl"
    rows = [
        {"id": "q1", "level": "both", "question": "?", "status": "kept"},
        {"id": "q2", "level": "direct", "question": "?", "status": "dropped"},
    ]
    questions.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    verdicts = [("q1", "quran:1:2", "relevant"), ("q1", "hadith:1", "relevant")]
    verdicts += [("q1", "hadith:2", "not"), ("q2", "hadith:3", "relevant")]
    judgments.write_text(
        "".join(
            json.dumps({"question_id": q, "doc": d, "verdict": v}) + "\n" for q, d, v in verdicts
        ),
        encoding="utf-8",
    )
    # Ayah 1:2 shares the passage named by 1:1.
    kept, relevant, judged = load_test_set(
        questions, judgments, lambda d: {"quran:1:2": "quran:1:1"}.get(d, d)
    )
    assert [q["id"] for q in kept] == ["q1"]
    assert relevant["q1"] == {"quran:1:1", "hadith:1"}

    rankings = {
        ("q1", "quran"): [("quran:1:1", 1.0)],
        ("q1", "hadith"): [("hadith:2", 2.0), ("hadith:9", 1.0)],
    }
    result = averages(rankings, kept, relevant, lambda unit: unit.split(":")[0])
    assert result["recall@5"] == 0.5
    assert pool({"s": rankings}, ["s"], kept, judged) == [("q1", "hadith:9")]

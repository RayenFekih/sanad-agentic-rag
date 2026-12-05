"""The integration test runs only when SANAD_TEST_OPENSEARCH_URL points at an OpenSearch."""

import os
from pathlib import Path

import pytest

from sanad_agentic_rag.search.documents import Document
from sanad_agentic_rag.search.embed import VectorCache
from sanad_agentic_rag.search.index import build_index, connect, index_body, vector_field

URL = os.environ.get("SANAD_TEST_OPENSEARCH_URL")
NAME = "sanad-test"


def test_each_model_gets_a_vector_field():
    assert vector_field("BAAI/bge-m3") == "vector_baai_bge_m3"
    properties = index_body({"BAAI/bge-m3": 4})["mappings"]["properties"]
    assert properties["vector_baai_bge_m3"] == {"type": "knn_vector", "dimension": 4}


def test_missing_vectors_stop_the_build_before_anything_is_deleted(tmp_path: Path):
    documents = [Document(id="hadith:1#1", record_ids=["hadith:1"], text="نص")]
    with VectorCache(tmp_path / "cache.db") as cache:
        with pytest.raises(ValueError, match="no cached"):
            # No client is needed: it must fail before using one.
            build_index(None, NAME, documents, {}, "e", ["m"], cache)


@pytest.mark.skipif(not URL, reason="needs OpenSearch")
def test_keyword_filter_and_exact_vector_search(tmp_path: Path):
    client = connect(URL)
    documents = [
        Document(id="hadith:1#1", record_ids=["hadith:1"], text="ذهب الولد إلى المدرسة"),
        Document(id="quran:1:1", record_ids=["quran:1:1"], text="الجو جميل اليوم"),
    ]
    metadata = {"hadith:1": {"category_ids": [1, 2], "grade": "درجة تجريبية"}}
    try:
        with VectorCache(tmp_path / "cache.db") as cache:
            cache.put("e", "m", [d.text for d in documents], [[1.0, 0.0], [0.0, 1.0]])
            assert build_index(client, NAME, documents, metadata, "e", ["m"], cache) == 2

        def ids(query: dict) -> list[str]:
            hits = client.search(index=NAME, body={"query": query})["hits"]["hits"]
            return [hit["_id"] for hit in hits]

        # Matching copies unify alef forms, so a query without the hamza finds the word.
        assert ids({"match": {"text": "الي"}}) == ["hadith:1#1"]
        assert ids({"match": {"text.trigram": "مدرس"}}) == ["hadith:1#1"]
        assert ids({"match": {"text.stemmed": "مدرسه"}}) == ["hadith:1#1"]
        assert ids({"term": {"category_ids": 2}}) == ["hadith:1#1"]
        assert ids({"term": {"grade": "درجة تجريبية"}}) == ["hadith:1#1"]
        nearest = {
            "script_score": {
                "query": {"match_all": {}},
                "script": {
                    "lang": "knn",
                    "source": "knn_score",
                    "params": {
                        "field": "vector_m",
                        "query_value": [0.1, 0.9],
                        "space_type": "cosinesimil",
                    },
                },
            }
        }
        assert ids(nearest) == ["quran:1:1", "hadith:1#1"]
    finally:
        client.indices.delete(index=NAME, params={"ignore_unavailable": "true"})

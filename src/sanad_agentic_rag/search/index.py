"""The OpenSearch indexes, rebuilt from the store and the vector cache. No API calls happen here.

Search uses one index. For the benchmark there is one per Quran version, each also holding the
hadith, so the two versions cannot affect each other's keyword scores. Every model has its own
vector field, searched exactly. The text kept here is a cleaned matching copy, for search only and
never displayed.
"""

import re
from collections.abc import Iterator

from opensearchpy import OpenSearch, helpers

from sanad_agentic_rag.normalize import matching_copy
from sanad_agentic_rag.search.documents import Document
from sanad_agentic_rag.search.embed import VectorCache
from sanad_agentic_rag.store import Store

# What search uses.
SEARCH_INDEX = "sanad"
# Index name suffix for each Quran version compared by the benchmark.
VARIANTS = ("tafsir", "ayat-tafsir")
# Keyword fields: whole words, light Arabic stemming, and runs of three characters.
KEYWORD_FIELDS = ("text", "text.stemmed", "text.trigram")


def connect(url: str) -> OpenSearch:
    # The researchers search at once, and a server answers several questions at once.
    return OpenSearch(url, timeout=60, max_retries=3, retry_on_timeout=True, pool_maxsize=20)


def index_name(variant: str, prefix: str = "sanad") -> str:
    return f"{prefix}-{variant}"


def vector_field(model: str) -> str:
    return "vector_" + re.sub(r"[^a-z0-9]+", "_", model.lower()).strip("_")


def index_body(dimensions: dict[str, int]) -> dict:
    """Settings and mappings. `dimensions` maps each model to its vector size."""
    return {
        "settings": {
            "number_of_shards": 1,
            "number_of_replicas": 0,
            "analysis": {
                "tokenizer": {
                    "trigrams": {
                        "type": "ngram",
                        "min_gram": 3,
                        "max_gram": 3,
                        "token_chars": ["letter", "digit"],
                    }
                },
                "analyzer": {"trigrams": {"type": "custom", "tokenizer": "trigrams"}},
            },
        },
        "mappings": {
            "dynamic": "strict",
            "properties": {
                "type": {"type": "keyword"},
                "record_ids": {"type": "keyword"},
                "category_ids": {"type": "integer"},
                "grade": {"type": "keyword"},
                "text": {
                    "type": "text",
                    "analyzer": "standard",
                    "fields": {
                        "stemmed": {"type": "text", "analyzer": "arabic"},
                        "trigram": {"type": "text", "analyzer": "trigrams"},
                    },
                },
                **{
                    vector_field(model): {"type": "knn_vector", "dimension": size}
                    for model, size in dimensions.items()
                },
            },
        },
    }


def hadith_metadata(store: Store) -> dict[str, dict]:
    """Filter values by record ID. Categories include every parent, so a parent filter matches."""
    parents = {category.id: category.parent_id for category in store.iter_categories()}
    metadata = {}
    for hadith in store.iter_hadith():
        categories: set[int] = set()
        for category in hadith.category_ids:
            while category in parents and category not in categories:
                categories.add(category)
                category = parents[category]
        metadata[f"hadith:{hadith.id}"] = {
            "category_ids": sorted(categories),
            "grade": hadith.grade,
        }
    return metadata


def _sources(
    documents: list[Document],
    metadata: dict[str, dict],
    endpoint: str,
    models: list[str],
    cache: VectorCache,
) -> Iterator[tuple[str, dict]]:
    for document in documents:
        kind = document.record_ids[0].partition(":")[0]
        source = {
            "type": kind,
            "record_ids": document.record_ids,
            "text": matching_copy(document.text),
            **metadata.get(document.record_ids[0], {}),
        }
        for model in models:
            vector = cache.get(endpoint, model, document.text)
            if vector is None:
                raise ValueError(
                    f"no cached {model} vector for {document.id} from {endpoint}; run index first"
                )
            source[vector_field(model)] = vector
        yield document.id, source


def build_index(
    client: OpenSearch,
    name: str,
    documents: list[Document],
    metadata: dict[str, dict],
    endpoint: str,
    models: list[str],
    cache: VectorCache,
) -> int:
    """Replace one index. Returns how many documents it holds."""
    # Every vector is checked before the old index is deleted.
    dimensions = {}
    for model in models:
        for document in documents:
            vector = cache.get(endpoint, model, document.text)
            if vector is None:
                raise ValueError(
                    f"no cached {model} vector for {document.id} from {endpoint}; run index first"
                )
            dimensions[model] = len(vector)

    client.indices.delete(index=name, params={"ignore_unavailable": "true"})
    client.indices.create(index=name, body=index_body(dimensions))
    actions = (
        {"_index": name, "_id": document_id, "_source": source}
        for document_id, source in _sources(documents, metadata, endpoint, models, cache)
    )
    helpers.bulk(client, actions, chunk_size=200)
    client.indices.refresh(index=name)
    return client.count(index=name)["count"]

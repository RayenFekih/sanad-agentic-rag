"""Embedding cost. Nothing here calls an API yet."""

from sanad_agentic_rag.models import Record
from sanad_agentic_rag.search.documents import Count, Document, count_tokens

# US dollars per million tokens: provider list prices read from third parties, not TunAI's.
LIST_PRICES = {"text-embedding-3-large": 0.13, "BAAI/bge-m3": 0.01}
MODEL_TOKEN_LIMIT = 8191


class Estimate(Record):
    documents: int
    tokens: int
    longest: int


def estimate(documents: list[Document], count: Count = count_tokens) -> Estimate:
    """Identical texts are counted once, as they are only embedded once."""
    sizes = [count(text) for text in {document.text for document in documents}]
    return Estimate(documents=len(sizes), tokens=sum(sizes), longest=max(sizes, default=0))

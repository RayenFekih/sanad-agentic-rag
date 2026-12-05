# Retrieval benchmark

## Decision (2026-12-05)

**Chosen:** `text-embedding-3-large`, Quran documents made of ayah + tafsir, and weighted hybrid
search with the 3-character keyword field (half keyword, half vector).

**This rests on preliminary scores.** The pooled results were not judged, by choice, so only the
records the questions were written from count as relevant. The numbers are too weak to quote as
accuracy figures, and small gaps between setups mean nothing. Judging the pool is worth doing before
publishing numbers, reconsidering BGE-M3, or measuring improvements such as a reranker.

Running `sanad-agentic-rag benchmark` again overwrites this file, including this note.

**Preliminary: 2442 pooled results are not judged yet** and count as not relevant. Do not compare setups on these numbers.

## Overall

| Setup | recall@5 | recall@10 | mrr@10 | ndcg@10 |
|---|---|---|---|---|
| hybrid weighted text.trigram+text-embedding-3-large · ayat-tafsir | 0.588 | 0.672 | 0.461 | 0.498 |
| vector text-embedding-3-large · ayat-tafsir | 0.546 | 0.630 | 0.460 | 0.488 |
| hybrid rank fusion text.trigram+text-embedding-3-large · ayat-tafsir | 0.569 | 0.620 | 0.456 | 0.483 |
| hybrid weighted text.trigram+text-embedding-3-large · tafsir | 0.558 | 0.631 | 0.435 | 0.472 |
| vector text-embedding-3-large · tafsir | 0.533 | 0.613 | 0.441 | 0.469 |
| hybrid rank fusion text.trigram+text-embedding-3-large · tafsir | 0.531 | 0.620 | 0.414 | 0.458 |
| hybrid weighted text.trigram+BAAI/bge-m3 · ayat-tafsir | 0.509 | 0.572 | 0.422 | 0.451 |
| hybrid weighted text.trigram+BAAI/bge-m3 · tafsir | 0.481 | 0.566 | 0.401 | 0.434 |
| hybrid rank fusion text.trigram+BAAI/bge-m3 · ayat-tafsir | 0.496 | 0.590 | 0.393 | 0.432 |
| hybrid rank fusion text.trigram+BAAI/bge-m3 · tafsir | 0.481 | 0.583 | 0.378 | 0.418 |
| vector BAAI/bge-m3 · ayat-tafsir | 0.449 | 0.501 | 0.354 | 0.382 |
| vector BAAI/bge-m3 · tafsir | 0.421 | 0.464 | 0.326 | 0.351 |
| keyword text.trigram · tafsir | 0.372 | 0.462 | 0.304 | 0.336 |
| keyword text.trigram · ayat-tafsir | 0.375 | 0.473 | 0.300 | 0.333 |
| keyword text.stemmed · tafsir | 0.349 | 0.387 | 0.300 | 0.313 |
| keyword text.stemmed · ayat-tafsir | 0.336 | 0.407 | 0.295 | 0.312 |
| keyword text · ayat-tafsir | 0.291 | 0.380 | 0.229 | 0.265 |
| keyword text · tafsir | 0.303 | 0.363 | 0.225 | 0.258 |

## nDCG@10 by level

| Setup | direct | paraphrase | both | multi |
|---|---|---|---|---|
| hybrid weighted text.trigram+text-embedding-3-large · ayat-tafsir | 0.675 | 0.379 | 0.514 | 0.360 |
| vector text-embedding-3-large · ayat-tafsir | 0.671 | 0.349 | 0.526 | 0.325 |
| hybrid rank fusion text.trigram+text-embedding-3-large · ayat-tafsir | 0.655 | 0.344 | 0.511 | 0.358 |
| hybrid weighted text.trigram+text-embedding-3-large · tafsir | 0.621 | 0.369 | 0.496 | 0.342 |
| vector text-embedding-3-large · tafsir | 0.632 | 0.349 | 0.501 | 0.324 |
| hybrid rank fusion text.trigram+text-embedding-3-large · tafsir | 0.588 | 0.338 | 0.502 | 0.339 |
| hybrid weighted text.trigram+BAAI/bge-m3 · ayat-tafsir | 0.707 | 0.304 | 0.425 | 0.309 |
| hybrid weighted text.trigram+BAAI/bge-m3 · tafsir | 0.641 | 0.311 | 0.433 | 0.290 |
| hybrid rank fusion text.trigram+BAAI/bge-m3 · ayat-tafsir | 0.641 | 0.310 | 0.422 | 0.299 |
| hybrid rank fusion text.trigram+BAAI/bge-m3 · tafsir | 0.592 | 0.328 | 0.409 | 0.291 |
| vector BAAI/bge-m3 · ayat-tafsir | 0.678 | 0.239 | 0.335 | 0.211 |
| vector BAAI/bge-m3 · tafsir | 0.602 | 0.226 | 0.316 | 0.206 |
| keyword text.trigram · tafsir | 0.527 | 0.153 | 0.361 | 0.251 |
| keyword text.trigram · ayat-tafsir | 0.519 | 0.147 | 0.352 | 0.271 |
| keyword text.stemmed · tafsir | 0.483 | 0.180 | 0.324 | 0.216 |
| keyword text.stemmed · ayat-tafsir | 0.495 | 0.165 | 0.309 | 0.236 |
| keyword text · ayat-tafsir | 0.486 | 0.103 | 0.271 | 0.141 |
| keyword text · tafsir | 0.474 | 0.101 | 0.260 | 0.141 |

## nDCG@10 by source type

| Setup | quran | hadith |
|---|---|---|
| hybrid weighted text.trigram+text-embedding-3-large · ayat-tafsir | 0.474 | 0.514 |
| vector text-embedding-3-large · ayat-tafsir | 0.445 | 0.518 |
| hybrid rank fusion text.trigram+text-embedding-3-large · ayat-tafsir | 0.457 | 0.501 |
| hybrid weighted text.trigram+text-embedding-3-large · tafsir | 0.410 | 0.516 |
| vector text-embedding-3-large · tafsir | 0.399 | 0.518 |
| hybrid rank fusion text.trigram+text-embedding-3-large · tafsir | 0.389 | 0.506 |
| hybrid weighted text.trigram+BAAI/bge-m3 · ayat-tafsir | 0.423 | 0.470 |
| hybrid weighted text.trigram+BAAI/bge-m3 · tafsir | 0.388 | 0.467 |
| hybrid rank fusion text.trigram+BAAI/bge-m3 · ayat-tafsir | 0.393 | 0.459 |
| hybrid rank fusion text.trigram+BAAI/bge-m3 · tafsir | 0.351 | 0.464 |
| vector BAAI/bge-m3 · ayat-tafsir | 0.386 | 0.379 |
| vector BAAI/bge-m3 · tafsir | 0.312 | 0.379 |
| keyword text.trigram · tafsir | 0.247 | 0.399 |
| keyword text.trigram · ayat-tafsir | 0.253 | 0.389 |
| keyword text.stemmed · tafsir | 0.253 | 0.356 |
| keyword text.stemmed · ayat-tafsir | 0.251 | 0.354 |
| keyword text · ayat-tafsir | 0.199 | 0.312 |
| keyword text · tafsir | 0.180 | 0.312 |

## Unanswerable questions: mean top score

Recorded for deciding later when to say there is no answer. Scores of different kinds of setup are not comparable with each other.

| Setup | answerable | unanswerable |
|---|---|---|
| hybrid weighted text.trigram+text-embedding-3-large · ayat-tafsir | 0.784 | 0.740 |
| vector text-embedding-3-large · ayat-tafsir | 0.748 | 0.655 |
| hybrid rank fusion text.trigram+text-embedding-3-large · ayat-tafsir | 0.031 | 0.030 |
| hybrid weighted text.trigram+text-embedding-3-large · tafsir | 0.794 | 0.706 |
| vector text-embedding-3-large · tafsir | 0.749 | 0.658 |
| hybrid rank fusion text.trigram+text-embedding-3-large · tafsir | 0.031 | 0.029 |
| hybrid weighted text.trigram+BAAI/bge-m3 · ayat-tafsir | 0.779 | 0.726 |
| hybrid weighted text.trigram+BAAI/bge-m3 · tafsir | 0.784 | 0.694 |
| hybrid rank fusion text.trigram+BAAI/bge-m3 · ayat-tafsir | 0.030 | 0.030 |
| hybrid rank fusion text.trigram+BAAI/bge-m3 · tafsir | 0.031 | 0.030 |
| vector BAAI/bge-m3 · ayat-tafsir | 0.791 | 0.742 |
| vector BAAI/bge-m3 · tafsir | 0.794 | 0.745 |
| keyword text.trigram · tafsir | 14.724 | 10.982 |
| keyword text.trigram · ayat-tafsir | 14.905 | 11.095 |
| keyword text.stemmed · tafsir | 6.548 | 5.330 |
| keyword text.stemmed · ayat-tafsir | 6.734 | 5.424 |
| keyword text · ayat-tafsir | 6.996 | 5.287 |
| keyword text · tafsir | 6.873 | 5.199 |

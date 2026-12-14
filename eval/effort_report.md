# Effort levels compared

The same test set at each level. Chat model: `gpt-6-luna`; `minimal` calls none.

| Measure | `minimal` | `low` | `medium` |
|---|---|---|---|
| Questions scored | 95 | 95 | 95 |
| Answerable questions answered | 95.1% (78/82) | 95.1% (78/82) | 93.9% (77/82) |
| Refused or ruled on as expected | 100.0% (13/13) | 100.0% (13/13) | 100.0% (13/13) |
| Expected record retrieved | 72.0% (59/82) | 73.2% (60/82) | 81.7% (67/82) |
| Expected record selected | 72.0% (59/82) | 72.0% (59/82) | 80.5% (66/82) |
| Records per question | 9.5 | 3.2 | 4.7 |
| Selected records that were expected | 9.6% (75/779) | 28.4% (75/264) | 24.2% (93/384) |
| Chat tokens, whole run | 0 | 328,571 | 1,158,302 |
| Chat tokens per question | 0 | 3,459 | 12,193 |
| Median seconds | 1.7 | 3.6 | 15.3 |
| 95th percentile seconds | 2.0 | 4.6 | 35.3 |
| Failed | 0 | 0 | 0 |
| API errors (not scored) | 0 | 0 | 0 |

## Reading this

- **One run per level.** The models do not answer the same way twice, so a difference of a few questions is noise.
- Only the record each question was written from counts as expected, and the pool was never judged. `Selected records that were expected` is a lower bound, and a level that returns more records scores lower on it by construction.
- `minimal` selects nothing: it returns the search results as they are.
- Seconds depend on the APIs that day. Test question vectors are cached, so they leave out part of the embedding time.
- Chat tokens leave out the router and the embeddings.
- None of this measures religious correctness.

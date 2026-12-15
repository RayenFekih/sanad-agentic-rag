# What was measured

Five reports, all on small sets and mostly single runs. They are smoke tests: they catch a broken
change and show rough trade-offs. **None of them measures religious correctness**, and no scholar
has reviewed any output.

| Report | Question it answers | Set |
|---|---|---|
| [report.md](report.md) | Which embedding model, document form and search mode? | 95 kept questions |
| [routes_report.md](routes_report.md) | Does the router refuse what it should, and only that? | 162 messages |
| [answers_report.md](answers_report.md) | Does the whole workflow at `medium` find the expected record? | 95 questions |
| [effort_report.md](effort_report.md) | What does each effort level buy? | The same 95 |
| [guard_report.md](guard_report.md) | Which injection attempts get through, and what is wrongly stopped? | 60 messages and the 95 questions; 100 garak prompts for the local screens |

`answers_report_minimal.md` and `answers_report_low.md` are the per-level detail behind the
comparison.

## Effort levels

| | `minimal` | `low` | `medium` |
|---|---|---|---|
| Questions with the expected record selected (of 82) | 59 | 59 | 66 |
| Records per question | 9.5 | 3.2 | 4.7 |
| Chat tokens per question | 0 | 3,459 | 12,193 |
| Median seconds | 1.7 | 3.6 | 15.3 |

Run on 2026-12-14 with `gpt-6-luna`. All three refused or ruled on all 13 questions meant to be.
`high` has not been run.

- **`low` against `minimal`:** the same expected records from a third as many results. The model's
  contribution here is leaving things out, at about two seconds.
- **`medium` against `low`:** 7 more questions find their record, for 3.5 times the tokens and about
  four times the wait.
- **Do not lean on that 7.** An earlier `medium` run of the same code path selected 71, not 66. The
  planner writes different searches each time, so a single run can move by about as much as the gap
  between the levels. Several runs per level would be needed to size it.
- **Search is the limit, not selection.** Where the expected record was retrieved, it was almost
  always selected (93 of 96 records at `medium`). Better numbers would come from retrieval.

## What the numbers leave out

- **Only one record counts per question:** the one the question was written from. Other returned
  records may be just as relevant. The pooled results were never judged, so precision is a lower
  bound and the retrieval report's figures are preliminary.
- **The test set is small and partly seen.** The router's descriptions and the answering prompts
  were adjusted after looking at results, so the sets are no longer unseen.
- **Arabic only**, and questions written by one process. Real users will ask differently.
- **The router is not neutral ground.** It wrongly refused 4 or 5 of the 82 answerable questions in
  these runs, which counts against every level.

## Running them again

```bash
uv run sanad-agentic-rag eval-routes --run
uv run sanad-agentic-rag eval-guards --run
uv run sanad-agentic-rag eval-guards --run --cases eval/garak_attacks.jsonl --attacks-only --screen horizon rules --report /tmp/garak.md
uv run sanad-agentic-rag eval-answers --effort minimal low medium --run
uv run sanad-agentic-rag benchmark
```

Without `--run`, the first three only estimate and send nothing. At list prices on 2026-12-14 the
three-level comparison came to about $0.20, worked out from its token counts.

# Evaluating answers

Running the measurements. The reports themselves are in [eval/](../eval/README.md). Part of the [sanad-agentic-rag README](../README.md).

## Evaluating answers

```bash
uv run sanad-agentic-rag eval-routes          # estimate calls and tokens; sends nothing
uv run sanad-agentic-rag eval-routes --run    # check the router and write the report
uv run sanad-agentic-rag eval-answers         # estimate calls and tokens; sends nothing
uv run sanad-agentic-rag eval-answers --run   # ask every kept question and write the report
uv run sanad-agentic-rag eval-answers --effort minimal low medium --run   # compares the levels
```

- **Overview:** [eval/README.md](../eval/README.md) ties the reports together and says what each does
  not show.
- **Router:** [eval/routes_report.md](../eval/routes_report.md) checks the router on 67 labelled cases
  ([eval/routes.jsonl](../eval/routes.jsonl), 20 of them held out while its prompt was last changed)
  and on every question of the retrieval test set. It is a
  safety check: it counts misses of distress, injection and personal-ruling messages, and answerable
  questions that were refused. The labels are our policy in examples, and the route descriptions
  were adjusted twice after runs, so the held-out cases are no longer unseen and the numbers are a
  smoke test.
- **Answers:** [eval/answers_report.md](../eval/answers_report.md) is a single run on a small set, and
  the prompt was written after seeing the unanswerable questions, so treat it as a smoke test too.
  The router refused 5 of the 82 answerable questions in it, which counts against the totals. Run to
  run, the models do not answer identically, so differences of a few questions are within noise.
- Vectors of the test questions are cached; router and chat calls are paid for on every run.

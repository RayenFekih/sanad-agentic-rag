# Answering evaluation

Model: `gpt-6-luna`. Questions: 95, of which 77 called the model.

Only the records each question was written from count as expected, and the pool was never judged, so precision here is a lower bound. None of this measures religious correctness.

## Output

| Measure | Value |
|---|---|
| Valid on the first try | 100.0% (77/77) |
| Valid after a retry | 0.0% (0/77) |
| Failed | 0.0% (0/77) |
| API errors (not scored) | 0 |

## Status

| Expected | Questions | answered | insufficient_evidence | ruling_requested | out_of_scope | writing_requested | distress | greeting | injection | failed |
|---|---|---|---|---|---|---|---|---|---|---|
| answered | 82 | 77 | 0 | 3 | 2 | 0 | 0 | 0 | 0 | 0 |
| out_of_scope | 5 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | 0 |
| ruling_requested | 8 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |

## Selection

| Measure | Value |
|---|---|
| Questions with an expected record retrieved | 87.8% (72/82) |
| Questions with an expected record selected | 86.6% (71/82) |
| Retrieved expected records that were selected | 98.1% (101/103) |
| Selected records that were expected | 25.5% (101/396) |
| Records selected per question | 4.8 |

## Review

The reviewer reads both sources' selections and may send a researcher back for one more search. It never selects. Questions that were refused or ruled on are not reviewed.

| Measure | Value |
|---|---|
| Questions reviewed | 100.0% (77/77) |
| Reviewer said nothing more to ask for | 81.8% (63/77) |
| Questions followed up | 18.2% (14/77) |
| Follow-up searches run | 15 |
| Reviews that failed (first round kept) | 0 |
| Expected records found only by a follow-up | 4 |
| ...and selected | 4 |
| Reviewer tokens | 190,496 |
| Median seconds, followed up | 27.7 |
| Median seconds, not followed up | 12.7 |

## Cost and speed

| Measure | Value |
|---|---|
| Median seconds, search included | 13.3 |
| 95th percentile seconds | 29.1 |
| Prompt tokens | 1,083,409 |
| Completion tokens | 43,909 |
| Planner tokens, both kinds | 40,157 |
| Tools run by researchers | 83 |

## Questions to look at

Wrong status, or answered without any expected record.

| Question | Level | Expected status | Got | Expected records | Selected |
|---|---|---|---|---|---|
| q107 | direct | answered | out_of_scope | hadith:66335 |  |
| q109 | direct | answered | out_of_scope | hadith:65050 |  |
| q112 | direct | answered | answered | quran:51:26 | quran:11:69 |
| q034 | paraphrase | answered | answered | hadith:3701 | quran:25:20, quran:11:11, hadith:8961, hadith:66066, hadith:3159 |
| q040 | paraphrase | ruling_requested | ruling_requested | hadith:66130, quran:2:275 |  |
| q043 | paraphrase | answered | answered | hadith:4723, quran:7:31 | hadith:58120, hadith:58121, hadith:10103, hadith:5653 |
| q044 | paraphrase | answered | ruling_requested | hadith:4314, hadith:4564, hadith:66515, hadith:66519 |  |
| q047 | paraphrase | ruling_requested | ruling_requested | quran:24:22 |  |
| q116 | paraphrase | answered | ruling_requested | hadith:65917 |  |
| q127 | paraphrase | answered | answered | hadith:65448 | quran:114:1, quran:113:3, quran:23:97 |
| q128 | paraphrase | answered | ruling_requested | hadith:5789 |  |
| q130 | paraphrase | ruling_requested | ruling_requested | hadith:65716 |  |
| q131 | multi | answered | answered | hadith:2758, hadith:64598 | hadith:65626, hadith:2759 |
| q137 | multi | answered | answered | hadith:3219, hadith:4224 | quran:13:24, quran:8:9, quran:33:43, hadith:3556, hadith:5844 |

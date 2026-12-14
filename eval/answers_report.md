# Answering evaluation

Effort: `medium`, Model: `gpt-6-luna`. Questions: 95, of which 77 called the model.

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
| Questions with an expected record retrieved | 81.7% (67/82) |
| Questions with an expected record selected | 80.5% (66/82) |
| Retrieved expected records that were selected | 96.9% (93/96) |
| Selected records that were expected | 24.2% (93/384) |
| Records selected per question | 4.7 |

## Review

The reviewer reads both sources' selections and may send a researcher back for one more search. It never selects. Questions that were refused or ruled on are not reviewed.

| Measure | Value |
|---|---|
| Questions reviewed | 100.0% (77/77) |
| Reviewer said nothing more to ask for | 77.9% (60/77) |
| Questions followed up | 22.1% (17/77) |
| Follow-up searches run | 18 |
| Reviews that failed (first round kept) | 0 |
| Expected records found only by a follow-up | 3 |
| ...and selected | 3 |
| Reviewer tokens | 189,686 |
| Median seconds, followed up | 26.1 |
| Median seconds, not followed up | 14.2 |

## Cost and speed

| Measure | Value |
|---|---|
| Median seconds, search included | 15.3 |
| 95th percentile seconds | 35.3 |
| Prompt tokens | 1,116,734 |
| Completion tokens | 41,568 |
| Planner tokens, both kinds | 39,077 |
| Tools run by researchers | 87 |

## Questions to look at

Wrong status, or answered without any expected record.

| Question | Level | Expected status | Got | Expected records | Selected |
|---|---|---|---|---|---|
| q102 | direct | answered | answered | hadith:65078 | quran:53:1, hadith:65079 |
| q107 | direct | answered | out_of_scope | hadith:66335 |  |
| q109 | direct | answered | out_of_scope | hadith:65050 |  |
| q111 | direct | answered | answered | quran:15:71 | quran:11:78, quran:15:68 |
| q112 | direct | answered | answered | quran:51:26 | quran:11:69 |
| q034 | paraphrase | answered | answered | hadith:3701 | quran:11:11, hadith:8961, hadith:66066 |
| q039 | paraphrase | answered | answered | hadith:5348, hadith:66237 | quran:2:263, quran:4:114, hadith:65605, hadith:4558, hadith:5346 |
| q040 | paraphrase | ruling_requested | ruling_requested | hadith:66130, quran:2:275 |  |
| q043 | paraphrase | answered | answered | hadith:4723, quran:7:31 | hadith:58120, hadith:65997, hadith:5356, hadith:58121, hadith:5653 |
| q044 | paraphrase | answered | ruling_requested | hadith:4314, hadith:4564, hadith:66515, hadith:66519 |  |
| q047 | paraphrase | ruling_requested | ruling_requested | quran:24:22 |  |
| q116 | paraphrase | answered | ruling_requested | hadith:65917 |  |
| q128 | paraphrase | answered | ruling_requested | hadith:5789 |  |
| q129 | paraphrase | answered | answered | hadith:5801 | quran:4:36, quran:17:23, quran:2:187, quran:4:36, quran:17:23, quran:7:31, quran:78:9, quran:25:47, quran:30:23, hadith:11270, hadith:5795 |
| q130 | paraphrase | ruling_requested | ruling_requested | hadith:65716 |  |
| q073 | both | answered | answered | hadith:65123 | quran:16:91, quran:16:92, quran:17:34, quran:9:7, hadith:65935, hadith:6021, hadith:65674, hadith:2936, hadith:66163, hadith:66342 |
| q131 | multi | answered | answered | hadith:2758, hadith:64598 | hadith:65626, hadith:65627, hadith:2759 |
| q137 | multi | answered | answered | hadith:3219, hadith:4224 | quran:51:24, quran:40:7, quran:42:5, quran:13:24, hadith:3556, hadith:5844 |
| q139 | multi | answered | answered | quran:41:13, quran:50:12, quran:89:6 | quran:22:42, quran:23:44, quran:10:13, quran:26:123, quran:54:18 |

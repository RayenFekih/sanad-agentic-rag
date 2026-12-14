# Answering evaluation

Effort: `low`, Model: `gpt-6-luna`. Questions: 95, of which 79 called the model.

Only the records each question was written from count as expected, and the pool was never judged, so precision here is a lower bound. None of this measures religious correctness.

## Output

| Measure | Value |
|---|---|
| Valid on the first try | 100.0% (79/79) |
| Valid after a retry | 0.0% (0/79) |
| Failed | 0.0% (0/79) |
| API errors (not scored) | 0 |

## Status

| Expected | Questions | answered | insufficient_evidence | ruling_requested | out_of_scope | writing_requested | distress | greeting | injection | failed |
|---|---|---|---|---|---|---|---|---|---|---|
| answered | 82 | 78 | 1 | 2 | 1 | 0 | 0 | 0 | 0 | 0 |
| out_of_scope | 5 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | 0 |
| ruling_requested | 8 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |

## Selection

| Measure | Value |
|---|---|
| Questions with an expected record retrieved | 73.2% (60/82) |
| Questions with an expected record selected | 72.0% (59/82) |
| Retrieved expected records that were selected | 97.4% (75/77) |
| Selected records that were expected | 28.4% (75/264) |
| Records selected per question | 3.2 |

## Review

The reviewer reads both sources' selections and may send a researcher back for one more search. It never selects. Questions that were refused or ruled on are not reviewed.

| Measure | Value |
|---|---|
| Questions reviewed | 0.0% (0/79) |
| Reviewer said nothing more to ask for | n/a |
| Questions followed up | n/a |
| Follow-up searches run | 0 |
| Reviews that failed (first round kept) | 0 |
| Expected records found only by a follow-up | 0 |
| ...and selected | 0 |
| Reviewer tokens | 0 |
| Median seconds, followed up | n/a |
| Median seconds, not followed up | 3.6 |

## Cost and speed

| Measure | Value |
|---|---|
| Median seconds, search included | 3.6 |
| 95th percentile seconds | 4.6 |
| Prompt tokens | 324,645 |
| Completion tokens | 3,926 |
| Planner tokens, both kinds | 0 |
| Tools run by researchers | 0 |

## Questions to look at

Wrong status, or answered without any expected record.

| Question | Level | Expected status | Got | Expected records | Selected |
|---|---|---|---|---|---|
| q102 | direct | answered | answered | hadith:65078 | hadith:65079 |
| q107 | direct | answered | out_of_scope | hadith:66335 |  |
| q111 | direct | answered | answered | quran:15:71 | quran:11:78, quran:15:68 |
| q112 | direct | answered | answered | quran:51:26 | quran:11:69, quran:51:24 |
| q034 | paraphrase | answered | answered | hadith:3701 | quran:21:83 |
| q036 | paraphrase | answered | insufficient_evidence | quran:49:6 |  |
| q039 | paraphrase | answered | answered | hadith:5348, hadith:66237 | hadith:5815, hadith:5346 |
| q040 | paraphrase | ruling_requested | ruling_requested | hadith:66130, quran:2:275 |  |
| q043 | paraphrase | answered | answered | hadith:4723, quran:7:31 | hadith:58121, hadith:5653 |
| q047 | paraphrase | ruling_requested | ruling_requested | quran:24:22 |  |
| q116 | paraphrase | answered | ruling_requested | hadith:65917 |  |
| q122 | paraphrase | answered | answered | hadith:65816 | hadith:6613, hadith:5818 |
| q123 | paraphrase | answered | answered | hadith:4225 | hadith:58122, hadith:66029, hadith:4948 |
| q127 | paraphrase | answered | answered | hadith:65448 | quran:113:3, hadith:66086 |
| q128 | paraphrase | answered | ruling_requested | hadith:5789 |  |
| q129 | paraphrase | answered | answered | hadith:5801 | hadith:11270 |
| q130 | paraphrase | ruling_requested | ruling_requested | hadith:65716 |  |
| q061 | both | answered | answered | hadith:66269, quran:4:10 | quran:4:6, quran:17:34, quran:93:9, quran:89:17 |
| q072 | both | answered | answered | quran:62:10 | quran:23:51, quran:34:39, hadith:66538, hadith:4721 |
| q073 | both | answered | answered | hadith:65123 | quran:16:91, quran:16:92, quran:17:34, hadith:6021, hadith:65935, hadith:65674 |
| q080 | multi | answered | answered | hadith:5326, hadith:5437, quran:49:11, quran:49:12 | hadith:4303, hadith:3579, hadith:66289 |
| q087 | multi | answered | answered | hadith:5512, quran:24:22, quran:3:134 | quran:42:40, quran:42:37, quran:4:149, quran:42:43, quran:41:34, hadith:65784, hadith:3863, hadith:3287 |
| q131 | multi | answered | answered | hadith:2758, hadith:64598 | hadith:2759 |
| q136 | multi | answered | answered | hadith:3230 | hadith:3185, hadith:10924 |
| q137 | multi | answered | answered | hadith:3219, hadith:4224 | quran:11:69, hadith:5844, hadith:65386, hadith:65736, hadith:10553 |
| q139 | multi | answered | answered | quran:41:13, quran:50:12, quran:89:6 | quran:40:5, quran:39:25, quran:54:18, quran:26:123 |

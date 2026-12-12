# Answering evaluation

Model: `gpt-6-luna`. Questions: 95, of which 74 called the model.

Only the records each question was written from count as expected, and the pool was never judged, so precision here is a lower bound. None of this measures religious correctness.

## Output

| Measure | Value |
|---|---|
| Valid on the first try | 100.0% (74/74) |
| Valid after a retry | 0.0% (0/74) |
| Failed | 0.0% (0/74) |
| API errors (not scored) | 0 |

## Status

| Expected | Questions | answered | insufficient_evidence | ruling_requested | out_of_scope | writing_requested | distress | greeting | injection | failed |
|---|---|---|---|---|---|---|---|---|---|---|
| answered | 85 | 74 | 0 | 10 | 1 | 0 | 0 | 0 | 0 | 0 |
| out_of_scope | 5 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | 0 |
| ruling_requested | 5 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |

## Selection

| Measure | Value |
|---|---|
| Questions with an expected record retrieved | 72.9% (62/85) |
| Questions with an expected record selected | 71.8% (61/85) |
| Retrieved expected records that were selected | 96.7% (88/91) |
| Selected records that were expected | 24.0% (88/367) |
| Records selected per question | 4.3 |

## Cost and speed

| Measure | Value |
|---|---|
| Median seconds, search included | 12.0 |
| 95th percentile seconds | 20.8 |
| Prompt tokens | 728,842 |
| Completion tokens | 21,385 |
| Planner tokens, both kinds | 38,565 |
| Tools run by researchers | 47 |

## Questions to look at

Wrong status, or answered without any expected record.

| Question | Level | Expected status | Got | Expected records | Selected |
|---|---|---|---|---|---|
| q107 | direct | answered | out_of_scope | hadith:66335 |  |
| q111 | direct | answered | answered | quran:15:71 | quran:11:78, quran:15:68 |
| q112 | direct | answered | answered | quran:51:26 | quran:11:69, quran:51:24 |
| q034 | paraphrase | answered | answered | hadith:3701 | quran:11:11, quran:25:20, quran:21:83, hadith:8961, hadith:3553, hadith:66066, hadith:3159 |
| q039 | paraphrase | answered | ruling_requested | hadith:5348, hadith:66237 |  |
| q040 | paraphrase | answered | ruling_requested | hadith:66130, quran:2:275 |  |
| q043 | paraphrase | answered | answered | hadith:4723, quran:7:31 | hadith:58120, hadith:65997, hadith:5356, hadith:58121, hadith:5653 |
| q044 | paraphrase | answered | ruling_requested | hadith:4314, hadith:4564, hadith:66515, hadith:66519 |  |
| q047 | paraphrase | answered | ruling_requested | quran:24:22 |  |
| q050 | paraphrase | answered | ruling_requested | hadith:10100 |  |
| q052 | paraphrase | answered | ruling_requested | hadith:4295, quran:2:286 |  |
| q116 | paraphrase | answered | ruling_requested | hadith:65917 |  |
| q122 | paraphrase | answered | answered | hadith:65816 | hadith:4239, hadith:10966, hadith:6613 |
| q123 | paraphrase | answered | answered | hadith:4225 | hadith:58122, hadith:58123, hadith:4948, hadith:66029 |
| q127 | paraphrase | answered | answered | hadith:65448 | quran:114:1, quran:113:3, quran:41:36, quran:23:97, hadith:66086 |
| q128 | paraphrase | answered | ruling_requested | hadith:5789 |  |
| q129 | paraphrase | answered | ruling_requested | hadith:5801 |  |
| q130 | paraphrase | answered | ruling_requested | hadith:65716 |  |
| q072 | both | answered | answered | quran:62:10 | quran:67:15, quran:23:51, quran:34:39, quran:17:19, quran:11:86, hadith:66538, hadith:4721, hadith:66148 |
| q073 | both | answered | answered | hadith:65123 | quran:16:91, quran:16:92, quran:17:34, quran:9:7, hadith:65935, hadith:6021, hadith:2980 |
| q131 | multi | answered | answered | hadith:2758, hadith:64598 | hadith:65626, hadith:65627, hadith:2759 |
| q136 | multi | answered | answered | hadith:3230 | hadith:3185, hadith:10924 |
| q137 | multi | answered | answered | hadith:3219, hadith:4224 | quran:16:31, quran:13:24, quran:11:69, quran:51:24, hadith:10553, hadith:5844, hadith:65386, hadith:65736 |
| q139 | multi | answered | answered | quran:41:13, quran:50:12, quran:89:6 | quran:40:5, quran:10:13, quran:39:25, quran:26:123, quran:11:60, quran:54:18 |

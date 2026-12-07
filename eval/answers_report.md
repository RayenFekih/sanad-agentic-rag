# Answering evaluation

Model: `gpt-6-luna`. Questions: 95, of which 95 called the model.

Only the records each question was written from count as expected, and the pool was never judged, so precision here is a lower bound. None of this measures religious correctness.

## Output

| Measure | Value |
|---|---|
| Valid on the first try | 100.0% (95/95) |
| Valid after a retry | 0.0% (0/95) |
| Failed | 0.0% (0/95) |
| API errors (not scored) | 0 |

## Status

| Expected | Questions | answered | insufficient_evidence | ruling_requested | failed |
|---|---|---|---|---|---|
| answered | 85 | 79 | 3 | 3 | 0 |
| insufficient_evidence | 5 | 0 | 5 | 0 | 0 |
| ruling_requested | 5 | 0 | 0 | 5 | 0 |

## Selection

| Measure | Value |
|---|---|
| Questions with an expected record retrieved | 72.9% (62/85) |
| Questions with an expected record selected | 70.6% (60/85) |
| Retrieved expected records that were selected | 96.2% (77/80) |
| Selected records that were expected | 31.0% (77/248) |
| Records selected per question | 2.9 |

## Cost and speed

| Measure | Value |
|---|---|
| Median seconds, search included | 5.0 |
| 95th percentile seconds | 7.2 |
| Prompt tokens | 336,396 |
| Completion tokens | 13,150 |

## Questions to look at

Wrong status, or answered without any expected record.

| Question | Level | Expected status | Got | Expected records | Selected |
|---|---|---|---|---|---|
| q102 | direct | answered | answered | hadith:65078 | hadith:65079 |
| q107 | direct | answered | answered | hadith:66335 | quran:3:155, hadith:66336 |
| q111 | direct | answered | answered | quran:15:71 | quran:11:78 |
| q112 | direct | answered | answered | quran:51:26 | quran:11:69, quran:51:24 |
| q034 | paraphrase | answered | answered | hadith:3701 | hadith:66066 |
| q036 | paraphrase | answered | insufficient_evidence | quran:49:6 |  |
| q039 | paraphrase | answered | answered | hadith:5348, hadith:66237 | hadith:5815, hadith:5346 |
| q040 | paraphrase | answered | ruling_requested | hadith:66130, quran:2:275 | quran:30:39 |
| q043 | paraphrase | answered | answered | hadith:4723, quran:7:31 | hadith:5653, hadith:58121, hadith:10876 |
| q047 | paraphrase | answered | ruling_requested | quran:24:22 | quran:30:38, quran:17:26, hadith:3863 |
| q122 | paraphrase | answered | insufficient_evidence | hadith:65816 |  |
| q123 | paraphrase | answered | answered | hadith:4225 | hadith:58122, hadith:4948 |
| q127 | paraphrase | answered | answered | hadith:65448 | quran:113:3 |
| q128 | paraphrase | answered | ruling_requested | hadith:5789 | hadith:5789, hadith:3734 |
| q129 | paraphrase | answered | answered | hadith:5801 | hadith:11270 |
| q130 | paraphrase | answered | answered | hadith:65716 | hadith:11292, hadith:4566 |
| q059 | both | answered | insufficient_evidence | hadith:5326, quran:49:12 |  |
| q061 | both | answered | answered | hadith:66269, quran:4:10 | quran:4:6, quran:17:34, quran:6:152, quran:93:9, quran:89:17, hadith:3468, hadith:3311, hadith:65290 |
| q072 | both | answered | answered | quran:62:10 | quran:34:39, quran:23:51, quran:17:20, hadith:66538, hadith:5372 |
| q073 | both | answered | answered | hadith:65123 | quran:16:91, quran:16:92, quran:17:34, quran:9:7 |
| q080 | multi | answered | answered | hadith:5326, hadith:5437, quran:49:11, quran:49:12 | quran:23:3, hadith:4303, hadith:3579, hadith:66289 |
| q087 | multi | answered | answered | hadith:5512, quran:24:22, quran:3:134 | quran:4:149, quran:42:40, quran:42:37, quran:42:43, quran:41:34, hadith:3287, hadith:3863, hadith:65784 |
| q131 | multi | answered | answered | hadith:2758, hadith:64598 | hadith:2759 |
| q136 | multi | answered | answered | hadith:3230 | hadith:3185, hadith:10924 |
| q137 | multi | answered | answered | hadith:3219, hadith:4224 | quran:11:69, hadith:5844 |
| q139 | multi | answered | answered | quran:41:13, quran:50:12, quran:89:6 | quran:40:5, quran:39:25, quran:54:18, quran:26:123 |

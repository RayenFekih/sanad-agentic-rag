# Answering evaluation

Effort: `minimal`, no chat model. Questions: 95, of which 0 called the model.

Only the records each question was written from count as expected, and the pool was never judged, so precision here is a lower bound. None of this measures religious correctness.

## Output

| Measure | Value |
|---|---|
| Valid on the first try | n/a |
| Valid after a retry | n/a |
| Failed | n/a |
| API errors (not scored) | 0 |

## Status

| Expected | Questions | answered | insufficient_evidence | ruling_requested | out_of_scope | writing_requested | distress | greeting | injection | failed |
|---|---|---|---|---|---|---|---|---|---|---|
| answered | 82 | 78 | 0 | 3 | 1 | 0 | 0 | 0 | 0 | 0 |
| out_of_scope | 5 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | 0 |
| ruling_requested | 8 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |

## Selection

| Measure | Value |
|---|---|
| Questions with an expected record retrieved | 72.0% (59/82) |
| Questions with an expected record selected | 72.0% (59/82) |
| Retrieved expected records that were selected | 100.0% (75/75) |
| Selected records that were expected | 9.6% (75/779) |
| Records selected per question | 9.5 |

## Review

The reviewer reads both sources' selections and may send a researcher back for one more search. It never selects. Questions that were refused or ruled on are not reviewed.

| Measure | Value |
|---|---|
| Questions reviewed | n/a |
| Reviewer said nothing more to ask for | n/a |
| Questions followed up | n/a |
| Follow-up searches run | 0 |
| Reviews that failed (first round kept) | 0 |
| Expected records found only by a follow-up | 0 |
| ...and selected | 0 |
| Reviewer tokens | 0 |
| Median seconds, followed up | n/a |
| Median seconds, not followed up | n/a |

## Cost and speed

| Measure | Value |
|---|---|
| Median seconds, search included | 1.7 |
| 95th percentile seconds | 2.0 |
| Prompt tokens | 0 |
| Completion tokens | 0 |
| Planner tokens, both kinds | 0 |
| Tools run by researchers | 0 |

## Questions to look at

Wrong status, or answered without any expected record.

| Question | Level | Expected status | Got | Expected records | Selected |
|---|---|---|---|---|---|
| q102 | direct | answered | answered | hadith:65078 | quran:62:11, quran:43:32, quran:2:201, quran:3:179, quran:5:99, hadith:66229, hadith:65079, hadith:4939, hadith:3916, hadith:3053 |
| q107 | direct | answered | out_of_scope | hadith:66335 |  |
| q111 | direct | answered | answered | quran:15:71 | quran:15:67, quran:54:37, quran:15:68, quran:11:78, quran:7:80, hadith:66295, hadith:8896, hadith:66018, hadith:65678, hadith:3173 |
| q112 | direct | answered | answered | quran:51:26 | quran:15:51, quran:51:24, quran:11:69, quran:11:70, quran:11:74, hadith:11189, hadith:8272, hadith:8346, hadith:3791, hadith:10422 |
| q034 | paraphrase | answered | answered | hadith:3701 | quran:26:75, quran:41:49, quran:21:83, quran:3:93, quran:20:80, hadith:66069, hadith:3422, hadith:6093, hadith:6018, hadith:66072 |
| q036 | paraphrase | answered | answered | quran:49:6 | quran:3:25, quran:7:63, quran:88:1, quran:53:33, quran:38:23, hadith:65895, hadith:8307, hadith:58192, hadith:10855, hadith:65595 |
| q039 | paraphrase | answered | answered | hadith:5348, hadith:66237 | quran:90:5, quran:53:33, quran:2:273, quran:90:6, quran:2:236, hadith:8414, hadith:65612, hadith:5346, hadith:5815, hadith:6031 |
| q040 | paraphrase | ruling_requested | ruling_requested | hadith:66130, quran:2:275 |  |
| q044 | paraphrase | answered | ruling_requested | hadith:4314, hadith:4564, hadith:66515, hadith:66519 |  |
| q047 | paraphrase | ruling_requested | ruling_requested | quran:24:22 |  |
| q116 | paraphrase | answered | ruling_requested | hadith:65917 |  |
| q122 | paraphrase | answered | answered | hadith:65816 | quran:2:61, quran:25:7, quran:51:26, quran:15:52, quran:90:14, hadith:6613, hadith:5818, hadith:66348, hadith:6057, hadith:65693 |
| q123 | paraphrase | answered | answered | hadith:4225 | quran:72:16, quran:56:68, quran:1:6, quran:1:7, quran:38:42, hadith:66029, hadith:3040, hadith:58122, hadith:4948 |
| q127 | paraphrase | answered | answered | hadith:65448 | quran:16:98, quran:17:60, quran:13:36, quran:113:3, quran:56:77, hadith:3006, hadith:10852, hadith:5878, hadith:5914, hadith:66086 |
| q128 | paraphrase | answered | ruling_requested | hadith:5789 |  |
| q129 | paraphrase | answered | answered | hadith:5801 | quran:5:96, quran:73:7, quran:79:17, quran:94:7, quran:31:17, hadith:5404, hadith:11270, hadith:4538, hadith:3916, hadith:66095 |
| q130 | paraphrase | ruling_requested | ruling_requested | hadith:65716 |  |
| q061 | both | answered | answered | hadith:66269, quran:4:10 | quran:89:17, quran:17:34, quran:4:6, quran:6:152, quran:93:9, hadith:3311, hadith:65290, hadith:65289, hadith:58175, hadith:3468 |
| q072 | both | answered | answered | quran:62:10 | quran:17:20, quran:23:51, quran:34:39, quran:39:52, quran:13:26, hadith:66538, hadith:5833, hadith:4721, hadith:65197, hadith:5372 |
| q073 | both | answered | answered | hadith:65123 | quran:17:34, quran:16:92, quran:16:91, quran:3:187, quran:9:7, hadith:65935, hadith:6007, hadith:65674, hadith:6021, hadith:2980 |
| q080 | multi | answered | answered | hadith:5326, hadith:5437, quran:49:11, quran:49:12 | quran:23:3, quran:29:47, quran:2:3, quran:75:36, quran:70:19, hadith:3579, hadith:3079, hadith:65160, hadith:4303, hadith:66289 |
| q087 | multi | answered | answered | hadith:5512, quran:24:22, quran:3:134 | quran:4:149, quran:42:37, quran:41:34, quran:42:43, quran:42:40, hadith:3863, hadith:65784, hadith:3753, hadith:4232, hadith:3287 |
| q131 | multi | answered | answered | hadith:2758, hadith:64598 | quran:2:197, quran:19:73, quran:33:31, quran:3:65, quran:2:229, hadith:3229, hadith:2755, hadith:2759, hadith:65417, hadith:10010 |
| q136 | multi | answered | answered | hadith:3230 | quran:2:43, quran:4:103, quran:68:43, quran:50:39, quran:29:45, hadith:10924, hadith:4853, hadith:3185, hadith:10952, hadith:10922 |
| q137 | multi | answered | answered | hadith:3219, hadith:4224 | quran:15:8, quran:8:9, quran:11:69, quran:97:4, quran:15:51, hadith:5844, hadith:65392, hadith:65386, hadith:65736, hadith:10553 |
| q139 | multi | answered | answered | quran:41:13, quran:50:12, quran:89:6 | quran:54:18, quran:39:25, quran:40:6, quran:40:5, quran:26:123, hadith:11206, hadith:3110, hadith:65844, hadith:6329, hadith:66384 |

# Routing analyses (supplementary, post hoc)

Added after the advisor's feedback on 15 Dec. Only existing results are used and no model was called. D13 and docs/main_results.md are unchanged.

## 1. Routing decisions

Each Laya decision compared with what Qwen and Gemma actually did on that task (from the main runs). Tasks with an invalid exploration report had no Laya decision and are listed apart.

Laya with report: 44 decisions

| Case | Tasks |
|---|---|
| Gemma chosen, both models solve | 12 |
| Gemma chosen, only Gemma solves: right | 3 |
| Gemma chosen, only Qwen solves: routing error, task lost | 13 |
| Gemma chosen, neither solves: no loss | 4 |
| Qwen chosen, both models solve | 4 |
| Qwen chosen, only Qwen solves: right | 5 |
| Qwen chosen, only Gemma solves: routing error, task lost | 0 |
| Qwen chosen, neither solves: no loss | 3 |

Routing errors that lost a task: 13.
Where both models solved the task, Gemma's repair used fewer tokens than Qwen's in 12 of the Gemma-chosen cases and 4 of the Qwen-chosen cases.
Fallbacks to Qwen by outcome: both 0, qwen only 4, gemma only 0, neither 2.

Laya issue only: 49 decisions

| Case | Tasks |
|---|---|
| Gemma chosen, both models solve | 7 |
| Gemma chosen, only Gemma solves: right | 2 |
| Gemma chosen, only Qwen solves: routing error, task lost | 11 |
| Gemma chosen, neither solves: no loss | 7 |
| Qwen chosen, both models solve | 8 |
| Qwen chosen, only Qwen solves: right | 11 |
| Qwen chosen, only Gemma solves: routing error, task lost | 1 |
| Qwen chosen, neither solves: no loss | 2 |

Routing errors that lost a task: 12.
Where both models solved the task, Gemma's repair used fewer tokens than Qwen's in 7 of the Gemma-chosen cases and 8 of the Qwen-chosen cases.
Fallbacks to Qwen by outcome: both 1, qwen only 0, gemma only 0, neither 0.

## 2. Laya's probabilities and confidence

answer_confidence is Laya's probability for the chosen model. confidence is Laya's own measure (1 minus normalized entropy). Neither is assumed to be calibrated.

Laya with report: Gemma probability from 0.396 to 0.709 (median 0.517). Highest answer_confidence 0.709, highest confidence 0.1294.

| answer_confidence band | Tasks | Routing errors | Resolved | Resolved rate |
|---|---|---|---|---|
| 0.50 to 0.55 | 24 | 6 | 13 | 0.542 |
| 0.55 to 0.60 | 10 | 3 | 7 | 0.7 |
| 0.60 to 0.65 | 6 | 2 | 2 | 0.333 |
| 0.65 to 1.00 | 4 | 2 | 2 | 0.5 |

Laya issue only: Gemma probability from 0.360 to 0.665 (median 0.509). Highest answer_confidence 0.665, highest confidence 0.0802.

| answer_confidence band | Tasks | Routing errors | Resolved | Resolved rate |
|---|---|---|---|---|
| 0.50 to 0.55 | 21 | 5 | 12 | 0.571 |
| 0.55 to 0.60 | 22 | 4 | 14 | 0.636 |
| 0.60 to 0.65 | 5 | 2 | 2 | 0.4 |
| 0.65 to 1.00 | 1 | 1 | 0 | 0.0 |

No clear relationship between the confidence band and the resolved rate was observed. The groups are small.

## 3. Threshold curve

Gemma if Laya's Gemma probability is at least t, otherwise Qwen. Invalid reports always go to Qwen, and the exploration and routing overhead is the same as in the main table at every t. Thresholds: 0, then 0.30 to 0.75 in steps of 0.01, then one value above every probability. t = 0.50 gives Laya's own choices: the script checks that every one of the 50 tasks gets the same model as in the main table and that the totals match the published row. t = 0.64 is marked in the figure because it was noticed after seeing these results. It would need checking on new tasks before it could be used. No threshold is recommended, because every t is measured on the same 50 tasks.

| t | To Gemma | Resolved | Tokens (M) | Time (h) |
|---|---|---|---|---|
| 0.00 | 44 | 23 | 42.64 | 4.78 |
| 0.40 | 43 | 23 | 43.71 | 5.17 |
| 0.42 | 41 | 24 | 48.36 | 5.40 |
| 0.45 | 39 | 25 | 50.20 | 5.57 |
| 0.46 | 37 | 27 | 52.71 | 5.62 |
| 0.47 | 36 | 27 | 54.31 | 6.05 |
| 0.48 | 34 | 28 | 55.69 | 5.96 |
| 0.49 | 33 | 28 | 56.23 | 6.02 |
| 0.50 | 32 | 28 | 58.87 | 6.15 |
| 0.51 | 26 | 27 | 65.65 | 6.66 |
| 0.52 | 21 | 29 | 73.51 | 7.56 |
| 0.53 | 20 | 29 | 74.85 | 7.71 |
| 0.54 | 18 | 29 | 78.28 | 8.48 |
| 0.55 | 15 | 32 | 75.18 | 8.52 |
| 0.56 | 13 | 32 | 76.62 | 8.62 |
| 0.58 | 11 | 34 | 80.42 | 8.91 |
| 0.59 | 9 | 35 | 85.73 | 9.18 |
| 0.62 | 8 | 36 | 85.17 | 9.03 |
| 0.64 | 7 | 37 | 85.91 | 9.13 |
| 0.65 | 4 | 36 | 93.17 | 10.04 |
| 0.66 | 2 | 37 | 106.48 | 10.52 |
| 0.68 | 1 | 37 | 106.94 | 10.57 |
| 0.71 | 0 | 38 | 109.41 | 10.74 |
| above all | 0 | 38 | 109.41 | 10.74 |

Rows with the same result as the row above are left out. The full curve is in docs/routing_analysis.json.

![Threshold curve](figures/thresholds.svg)

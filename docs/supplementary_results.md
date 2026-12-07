# Supplementary analyses (post hoc)

Proposed after the main results were seen. They do not change D13 or docs/main_results.md.

## Direct paired comparisons

| Policy | vs | Only policy solves | Only reference solves | McNemar p | Tokens diff (M) [95% CI] | Paired tasks | Time diff (h) [95% CI] | Paired tasks |
|---|---|---|---|---|---|---|---|---|
| Laya with report | Matched random | 4 | 5 | 1.0 | -12.23 [-48.19, 15.54] | 50 | 0.21 [-1.82, 2.15] | 50 |
| Laya with report | Laya, issue only (ablation) | 5 | 6 | 1.0 | -7.3 [-26.43, 13.46] | 50 | -0.53 [-2.23, 1.18] | 50 |
| Laya with report | One-file rule | 4 | 4 | 1.0 | -8.7 [-25.23, 6.63] | 50 | -1.23 [-2.7, 0.01] | 50 |

## Matched random repeated 10000 times (seed 2030, 32 tasks to Gemma per draw)

| Metric | Laya with report | Random draws mean | 95% range of draws | Monte Carlo tail probability |
|---|---|---|---|---|
| Resolved | 28.0 | 25.8 | 22.0 to 30.0 | 0.2085 |
| Tokens (M) | 58.87 | 53.17 | 39.35 to 68.54 | 0.7548 |
| Time (h) | 6.15 | 5.80 | 4.67 to 6.96 | 0.7234 |

Share of draws that solve at least as many tasks as Laya while using fewer tokens: 0.1533

Tail probability: share of random draws at least as good as Laya on that metric, (hits + 1) / (draws + 1).
It is conditional on the observed repair outcomes: one run per model, so run to run variation is not measured.
Laya totals include exploration and Laya overhead. Random draws have no overhead.

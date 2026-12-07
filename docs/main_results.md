| Policy | Resolved | To Gemma | Fallbacks | Tokens (M) | Overhead tokens (M) | Time (h) | Overhead time (h) |
|---|---|---|---|---|---|---|---|
| Always Qwen | 38/50 | 0 | 0 | 101.15 | 0.0 | 10.03 | 0.0 |
| Always Gemma | 19/50 | 50 | 0 | 26.37 | 0.0 | 3.41 | 0.0 |
| Random (p = 0.5) | 29/50 | 25 | 0 | 59.48 | 0.0 | 6.98 | 0.0 |
| Matched random | 29/50 | 32 | 0 | 71.1 | 0.0 | 5.94 | 0.0 |
| One-file rule | 28/50 | 30 | 6 | 67.56 | 8.256 | 7.38 | 0.701 |
| Laya with report | 28/50 | 32 | 6 | 58.87 | 8.266 | 6.15 | 0.702 |
| Laya, issue only (ablation) | 29/50 | 27 | 1 | 66.17 | 0.028 | 6.67 | 0.001 |
| Token-oracle (bound) | 41/50 | 28 | 0 | 63.64 | 0.0 | 5.6 | 0.0 |
| Time-oracle (bound) | 41/50 | 25 | 0 | 66.31 | 0.0 | 5.43 | 0.0 |

| Policy | vs | Only policy solves | Only reference solves | McNemar p | Tokens diff (M) [95% CI] | Paired tasks | Time diff (h) [95% CI] | Paired tasks |
|---|---|---|---|---|---|---|---|---|
| Always Qwen | Always Gemma | 22 | 3 | 0.0002 | 74.77 [45.14, 109.71] | 50 | 6.62 [4.23, 9.03] | 50 |
| Always Gemma | Always Qwen | 3 | 22 | 0.0002 | -74.77 [-109.71, -45.14] | 50 | -6.62 [-9.03, -4.23] | 50 |
| Random (p = 0.5) | Always Qwen | 2 | 11 | 0.0225 | -41.67 [-78.0, -12.65] | 50 | -3.05 [-5.15, -1.13] | 50 |
| Random (p = 0.5) | Always Gemma | 11 | 1 | 0.0063 | 33.11 [19.19, 48.59] | 50 | 3.57 [1.83, 5.52] | 50 |
| Matched random | Always Qwen | 3 | 12 | 0.0352 | -30.05 [-49.12, -8.52] | 50 | -4.1 [-6.25, -2.02] | 50 |
| Matched random | Always Gemma | 10 | 0 | 0.002 | 44.72 [21.53, 78.02] | 50 | 2.52 [1.07, 4.22] | 50 |
| One-file rule | Always Qwen | 2 | 12 | 0.0129 | -33.58 [-70.68, -0.98] | 50 | -2.66 [-4.89, -0.57] | 50 |
| One-file rule | Always Gemma | 10 | 1 | 0.0117 | 41.19 [21.8, 66.52] | 50 | 3.96 [2.19, 6.04] | 50 |
| Laya with report | Always Qwen | 3 | 13 | 0.0213 | -42.28 [-80.08, -8.35] | 50 | -3.89 [-6.24, -1.65] | 50 |
| Laya with report | Always Gemma | 9 | 0 | 0.0039 | 32.49 [15.77, 56.1] | 50 | 2.73 [1.35, 4.44] | 50 |
| Laya, issue only (ablation) | Always Qwen | 2 | 11 | 0.0225 | -34.98 [-70.6, -6.96] | 50 | -3.36 [-5.63, -1.27] | 50 |
| Laya, issue only (ablation) | Always Gemma | 11 | 1 | 0.0063 | 39.79 [25.14, 55.39] | 50 | 3.26 [1.76, 4.95] | 50 |
| Token-oracle (bound) | Always Qwen | 3 | 0 | 0.25 | -37.5 [-51.19, -24.76] | 50 | -4.43 [-6.56, -2.56] | 50 |
| Token-oracle (bound) | Always Gemma | 22 | 0 | 0.0 | 37.27 [8.16, 73.56] | 50 | 2.19 [0.5, 4.0] | 50 |
| Time-oracle (bound) | Always Qwen | 3 | 0 | 0.25 | -34.83 [-48.85, -22.11] | 50 | -4.6 [-6.69, -2.76] | 50 |
| Time-oracle (bound) | Always Gemma | 22 | 0 | 0.0 | 39.94 [10.81, 75.84] | 50 | 2.02 [0.32, 3.88] | 50 |

Tasks excluded as confirmed infrastructure failures (D12): 0.
Oracles use known outcomes and include no overhead. They are bounds. 'Uncertain' marks tasks where a missing cost leaves the cheapest choice open.
Bootstrap: 10000 paired resamples, seed 2029. A non-significant difference does not show equivalence.

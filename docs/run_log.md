# Run log

## 2026-11-15: pipeline check, task astropy__astropy-12907 (baseline arm, 1 task)

| | Qwen3.8 | Gemma-4-26B-A4B-it |
|---|---|---|
| Status | ok | ok |
| Elapsed (s) | 350 | 262 |
| Agent steps | 56 | 30 |
| Input / output tokens (summed over all model calls) | 934,140 / 43,262 | 497,759 / 27,906 |
| Files changed | astropy/modeling/separable.py, test file, changelog | mock_erfa.py, reproduce_issue.py (no source file changed) |

Notes:
- Purpose: Confirm the pipeline runs end to end with both models. 
- Repair success is unknown until the SWE-bench harness scores the patches.
- The repair sandbox has no project dependencies installed. Gemma created a mock of erfa, which suggests missing dependencies affected its attempt and it is not proven.
- Both models ran in the same sandbox image, so conditions are consistent. Missing dependencies may still affect models differently.
- Live container check during the Gemma run: user 1000:1000, bridge network, read-only root, all capabilities dropped, 4 GB memory, 2 CPUs, 512 process limit.

## 2026-11-16: pilot, 20 tasks (baseline arm)

Task list: docs/pilot_tasks.json. Same tasks, sandbox, timeout (1800 s) and worker count for both models.

| | Qwen3.8 | Gemma-4-26B-A4B-it |
|---|---|---|
| Finished (ok) | 18 | 20 |
| Timeout | 2 (matplotlib-20826, sphinx-8265) | 0 |
| Total run time | about 3.4 h | about 1 h |
| Typical agent steps | 50 to 80 | 10 to 35 |
| Tasks with a change to an existing file | 20 | 18 |
| Tasks with helper files added (reproduce, patch scripts) | 1 (changelog file only) | 19 |
| Tasks with environment files in the patch | 1 (matplotlib-20826) | 0 |

Notes:
- Repair success is not known yet. Patches still need scoring with the SWE-bench harness.
- Qwen matplotlib-20826: the patch has 2 source changes and 9,327 new environment files (mamba_root, toolchain, micromamba, build logs). The agent tried to build the project inside the sandbox.
- Gemma matplotlib-26291 and pytest-10081: no existing file changed, only helper scripts. These cannot fix the issue.
- Qwen sympy-13091 changes 23 files. This matches the scope of the issue (comparison methods in many classes).
- The sandbox has no project dependencies. Both models spent effort working around this.
- Live container check during both runs: user 1000:1000, bridge network, read-only root, all capabilities dropped, 4 GB memory, 2 CPUs, 512 processes.

## 2026-11-18: pilot scoring (local SWE-bench 4.1.0, preliminary)

Results and oracle bounds: docs/pilot_results.md (made by scripts/pilot_results.py).
- Qwen3.8 resolved 16/20, Gemma-4 resolved 8/20. No scoring errors.
- All 8 Gemma successes were also solved by Qwen in these runs.
- Success oracle: 16/20. Token-oracle: 16/20 with 18.7M tokens (Qwen alone: 36.3M).
- The harness image pull failed silently. Images were pulled by hand with VPN off, then scored with --clean false.
- Dataset revision at scoring time matched the pinned revision 78f471bf.

## 2026-11-23: Laya check and unit tests

- Laya endpoint works (connections were refused on 19 Nov test). scripts/laya_smoke_test.py gets a model choice with probabilities.
- Input limit observed: 512 tokens for the whole request. A 220-word report used 326 tokens, 385 input tokens in total. The question part takes about 59 tokens.
- The reply reports truncation (truncated, state_tokens_dropped). Every Laya call must check it.
- Added tests/test_scripts.py: 5 tests on synthetic data for list_patch_files.py, summarize_runs.py and pilot_results.py. All 5 pass.
- The first pytest run also searched data/ and added 176 __pycache__ folders there. No task files changed. The folders were removed and pytest.ini now limits pytest to tests/.

## 2026-11-25: aborted main runs

- Qwen3.8, runs/main/qwen38/baseline (started night of 24 Nov): stopped manually after 3 of 50 tasks, all timeouts. Task 1 recorded no usage, task 2 had 52 steps, task 3 only 13 steps in 30 min. A direct 2-word prompt took 77.8 s during the run. Likely server slowness, not certain for all 3.
- Gemma-4, runs/main/gemma4/baseline (25 Nov): stopped manually after 14 of 50 tasks. Rows 1 to 3 normal but row 4 (33 steps, 1766 s) ended just before the drop and may be affected. Rows 5 to 14: 0 steps, no usage, empty patch, about 900 s each, but status "ok" and exit code 0.
- Cause of the Gemma failure: FortiClient VPN disconnected by itself around 12:00. After reconnecting both models answered normally.
- Loc2Repair records a run with no model replies as "ok". This led to D11, D12 and scripts/supervise_run.py.
- Both folders are kept untouched. New attempts use new folders (baseline_r2).

## 2026-11-26: main repair runs completed

- Gemma-4, runs/main/gemma4/baseline_r2 (25 to 26 Nov): 50/50 rows, IDs match docs/main_tasks.json, 0 zero-step rows. 49 ok, 1 timeout. 3.41 h, median 6.7 s/step. Tokens 25.6M in, 0.78M out. Gate passed (0.1 to 0.2 s).
- Qwen3.8, runs/main/qwen38/baseline_r2 (26 Nov): 50/50 rows, IDs match, 0 zero-step rows. 44 ok, 6 timeouts. 10.03 h, median 7.4 s/step. Tokens 97.4M in, 3.71M out. Speed probe before start 2.0 to 5.5 s.
- Both runs: same laptop, sandbox, 1800 s timeout, gate (D11) and watchdog (D12). Watchdog final check passed for both.
- "ok" means the agent run completed, not that the task was solved. Results not inspected until the Laya design is frozen (D13).

## 2026-11-28: exploration smoke test (pilot task)

- Pilot task django__django-11532 (first in docs/pilot_tasks.json), runs/explore_smoke/gemma4. Gemma, configs/explore.yaml, sanitized task file, gate passed, watchdog final check passed.
- 5 steps, 21.6 s, 17,742 input and 1,336 output tokens. Workspace unchanged. No dataset hints and no test names in the prompt.
- Report extracted from the trajectory: all five sections, difficulty easy, both listed files exist. 118 words, so it failed the first 150-word minimum. The minimum was dropped (D13), and the same report is valid with the updated checker.
- Issue: commands placed after the watchdog in the same block did not run, because a child process read the rest of the script from stdin. Fixed by giving commands stdin from /dev/null.

## 2026-11-28: first real Laya call (pilot task)

- Smoke-test report (django__django-11532, 118 words) sent with the D13 question and criteria through src/stage_routing/laya_client.py.
- 1 attempt, no error, choice gemma-4, probabilities 0.5092 / 0.4908, confidence 0.0002, input_tokens 321, state_tokens 244, nothing dropped or truncated, 0.053 s.
- About 2.1 tokens per word and 77 tokens for the question, so about 200 words fit. Prompt target lowered to 120 to 200 words (D13).

## 2026-11-28: wrapper code and tests

- Laya client (src/stage_routing/laya_client.py, commit dd16eb0): fixed D13 question and criteria, reply validation, one shortening on truncation, 3 tries then Qwen fallback, every attempt recorded.
- Routing policies (src/stage_routing/policies.py, commit 82f4de0): always-Qwen, always-Gemma, random, matched random, one-file rule, Laya; duplicate IDs rejected; fallbacks listed with reasons.
- Comments added to the exploration, Laya and run scripts. Code checked unchanged by comparing the parsed code before and after.
- Tests: 23 passed (synthetic data, no network).

## 2026-11-30: pipeline for the live demonstration (not run yet)

- src/stage_routing/pipeline.py: one task ran end to end. Sanitized copy, gate (D11), Gemma exploration under the watchdog (600 s), report extraction, Laya decision (Qwen fallback without a valid report), gate for the chosen model, repair under the watchdog (1800 s, same input as the main runs). All steps recorded in summary.json. No real scoring is done.
- Stops before anything runs unless the sandbox is Docker with the expected image and network. Stops on a watchdog stop, a failed extraction or a report for another task. A repair watchdog stop is recorded and returns a non-zero exit code.
- Tests: 9 for the pipeline with fake commands, fake gate and fake Laya. 32 passed in total.
- The real live demonstration waits until D13 is approved and frozen.

## 2026-12-05: Exploration and Laya decisions on the main tasks

- D13 frozen on 3 Dec after approval (commit bebc2f0). Everything below follows it.
- Exploration: runs/main/explore/gemma4, 50 tasks, gate passed, watchdog final check passed.
- Reports: 44 valid, 6 invalid. 5 "repository changed", each a single reproduction script (reproduction.py or reproduce_issue.py) written despite the read-only instruction. 1 timeout (600 s).
- Exploration overhead: 8.09M input and 0.167M output tokens, 0.70 h, no missing usage. Valid reports 35 to 144 words (median 77). Difficulty given by Gemma: 34 easy, 10 medium, 0 hard.
- Laya with report: 44 decisions, 0 fallbacks, 0 truncated, largest input 318 tokens; 32 to Gemma. The 6 tasks without a valid report go to Qwen (D13), so 32 Gemma and 18 Qwen in total.
- Laya issue only (ablation): 50 decisions, 72 attempts, 23 truncated attempts, 22 shortened once, 1 fallback (still truncated), largest input 512 tokens; 27 to Gemma.
- All routing decisions were made and saved before any main repair outcome was opened. SHA-256 of the files at this point:
  - data/main/explore/laya_report.jsonl: c065656f4af68ae669120aa04280e9357b54a0c1abf8890e52482858b49c58ea
  - data/main/explore/laya_issue.jsonl: 130bd3ad016e88d7d2db01f4800fbc3ff20850349531e812691ae0b8ca3b5237
  - data/main/explore/reports.jsonl: 04b539bc2af15139ad1093184e965e99c7261f985a36acc5b0160a7867f27796
  - runs/main/explore/gemma4/baseline.jsonl: 3ece6df6f818ca9a1cad365950aad90c07b4297adc330dfc315b29439dea8c0c

## 2026-12-06: D7 cleaning before scoring

- Path-only survey of all 100 repair patches: no D7 or environment-like files in Qwen r2; in Gemma r2 only sympy__sympy-24066 (1 modified file, 238 new files: a downloaded mpmath archive and its unpacked tree, plus 2 helper scripts). Led to D13a.
- scripts/clean_patches.py run on both runs, cleaned copies in data/main/scoring/ (originals unchanged, fingerprints fb35a65b012a1e64 and e1c887647f2bd2d0 checked after the run).
- Qwen: 0 tasks cleaned. Gemma: 1 task, 236 paths removed (mpmath-1.3.0/ and mpmath.tar.gz). Kept in that patch: the fix in sympy/physics/units/unitsystem.py and the helper scripts patch_add.py and reproduce_issue.py.
- Raw and cleaned patches will both be scored (D7).

## 2026-12-06: Scoring preparation

- Checks before building predictions: swebench 4.1.0, loc2repair at the pinned commit with no tracked local changes and dataset revision 78f471bf655a3137b2e8a75af1501690ec009ec3, 447G free on the Docker drive.
- Harness predictions built in runs/main/harness/ with build-harness-predictions with default settings. Runs with a status other than ok and empty patches are left out.
  - Qwen: 44 predictions. 6 timeouts left out.
  - Gemma: 47 predictions. 1 timeout (django__django-11211) and 2 empty patches (django__django-11728, sphinx-doc__sphinx-7440) left out.
  - Gemma cleaned: 1 prediction (sympy__sympy-24066), built from a one-task folder in data/main/scoring/gemma_d7_runs/. The other 49 Gemma patches are identical in the cleaned file and the original run, so only this task is scored again.
- Checked: prediction IDs unique, all in docs/main_tasks.json, exactly the eligible rows, each patch identical to its run.
- All 50 SWE-bench images pulled and verified. Image IDs and digests saved in docs/images.tsv. 442G free after the pull.
- The 2 empty Gemma patches, checked in the trajectories:
  - sphinx-doc__sphinx-7440: 21 steps, submitted without changing any file.
  - django__django-11728: 3 steps. Step 2 had 23 commands in one reply, plus tool output written by the model itself. It was rejected with "Please always provide EXACTLY ONE action", so none of it ran. Step 3 claimed a fix and submitted. No file changed.
  - Both are agent failures. Server, sandbox and exit codes were normal. Counted as unresolved, denominator 50 for each model (D8).
- Scoring (92 evaluations: 44 + 47 + 1) not started. Waiting for the advisor's reply on the scoring environment until 7 Dec.

## 2026-12-07: main scoring and policy comparison

Scoring
- Local SWE-bench 4.1.0, same settings as the pilot (--max_workers 1, --cache_level env, --clean false). Version, pin and dataset revision checked again before scoring. Ran for about 66 minutes in total.
- Qwen (main-qwen38): 44 submitted, 38 resolved, 6 unresolved, 0 errors. 38/50.
- Gemma (main-gemma4): 47 submitted, 19 resolved, 28 unresolved, 0 errors. 19/50.
- Gemma cleaned (main-gemma4-d7, sympy__sympy-24066 only): resolved. It was also resolved in the raw run, so D7 cleaning changes no score. Gemma cleaned: 19/50.
- Report files checked: submitted IDs equal the prediction IDs in all three runs. 0 errors, 0 empty patches among harness submissions, 0 unstopped containers. The 2 empty Gemma repair outputs (django__django-11728, sphinx-doc__sphinx-7440) were not submitted to the harness and count as unresolved (D8). No confirmed infrastructure failures, so no task is excluded (D12).

Policy comparison
- All five inputs (both run files, reports, both Laya decision files) matched the hashes recorded in this log before scoring.
- First run stopped: "django__django-11728 finished but has no score". compare.py had no rule for a finished run with an empty patch. Fix: such a run counts as unresolved (D8) but only when the predicted_diff field exists and is empty. A missing field keeps the old behaviour. An empty patch scored as resolved stops the run with 3 new tests. A first version of the fix broke 3 existing tests because it treated a missing field as empty. It was reverted before the corrected version. 58 tests passed.
- Run with PYTHONPATH=src from the repository root.
- Totals include exploration and Laya overhead (compare.py, tokens = repair + overhead).
- Results in docs/main_results.md and docs/main_results.json:
  - Always Qwen 38/50, 101.15M tokens, 10.03 h.
  - Always Gemma 19/50, 26.37M, 3.41 h.
  - Laya with report 28/50, 58.87M (8.27M overhead), 6.15 h (0.70 h overhead). Against always Qwen: 3 only Laya, 13 only Qwen, McNemar p = 0.0213.
  - Matched random 29/50, 71.10M, 5.94 h. Random 29/50. Laya issue only 29/50. One-file rule 28/50. Token and time oracles 41/50 (bounds).
- Commit 03ccd4b.

## 2026-12-08: supplementary analyses (post hoc)

- Proposed after the main results were seen and recorded as a supplementary note in decisions.md (seed 2030). 
- Direct paired comparisons of Laya with report: against matched random 4 vs 5 tasks only one solves, against Laya issue only 5 vs 6, against the one-file rule 4 vs 4. McNemar p = 1.0 in all three. All token and time differences have 95% bootstrap confidence intervals that include zero.
- Matched random repeated 10,000 times, 32 tasks to Gemma per draw, no overhead:
  - Resolved: Laya 28, draws mean 25.8 (22 to 30), tail probability 0.2085.
  - Tokens: Laya 58.87M, draws mean 53.17M (39.35M to 68.54M), tail probability 0.7548.
  - Time: Laya 6.15 h, draws mean 5.80 h (4.67 to 6.96), tail probability 0.7234.
  - Share of draws with at least as many resolved and fewer tokens: 0.1533.
- The single matched random draw in the main table (71.10M tokens) is above the 95% range of the repeated draws. Its token gap against Laya is not representative.
- No statistically convincing advantage of Laya over random routing with the same model mix was shown under these conditions. One run per model, so run to run variation is not measured.
- Results in docs/supplementary_results.md and .json. 62 tests passed. Commit 0d504c0.

## 2026-12-12: live demonstration, task choice

- First rule: the first task in docs/main_tasks.json, whatever its earlier outcome. That gave astropy__astropy-13977 and it is rejected because Qwen timed out on it in the main run and so the demo could take about 40 minutes.
- Rule used instead and was fixed before running: the first task in docs/main_tasks.json where neither model timed out in the main runs. Task: django__django-11728.
- One task with full pipeline (src/stage_routing/pipeline.py): exploration, Laya decision, repair with the chosen model, then scoring of the patch.
- Output in runs/demo/django__django-11728_r2. All artifacts are kept including also if a step fails. The demo shows that the system works end to end. It is not part of the evaluation and does not change docs/main_results.md or D13.

## 2026-12-12: functional demonstration, task choice

- Rule fixed before running: the first task in docs/main_tasks.json that both models resolved in the main runs and that had a valid exploration report. Task: django__django-13028 (16 tasks meet the rule).
- Chosen for solvability to show the full pipeline working, including scoring. 
- Output in runs/demo/django__django-13028. D13 and the main results are unchanged.

## 2026-12-12: live demonstrations, results

- django__django-11728 (runs/demo/django__django-11728_r2): the exploration report was valid this time, Laya chose Gemma (0.6592, confidence 0.0744) and the Gemma repair timed out at 1800 s. Unresolved under D8, not scored. In the main run the same task had an invalid report (repository changed), so Laya was skipped and Qwen got it by fallback. A configuration check found the same code, settings, packages and task input as the main runs, so the difference came from the exploration agent acting differently between runs.
- django__django-13028, first try (runs/demo/django__django-13028): Laya chose Qwen. The repair gate failed because the first probe took 16.46 s (limit 10 s), so the pipeline stopped before the repair as designed.
- django__django-13028, second try (runs/demo/django__django-13028_r2): valid report, Laya chose Qwen (0.5943), gate passed, repair finished in 994.7 s (93 steps). Scored with SWE-bench 4.1.0 (run_id demo-django-13028): resolved.
- The full pipeline ran from exploration to a scored resolved repair. The demonstrations are separate from the evaluation and do not change D13 or the main results.

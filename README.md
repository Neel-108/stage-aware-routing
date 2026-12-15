# Stage-Aware Model Routing for Coding Agents

ITMO University, Master's research project (NIR), Semester 1, 2026/27.

Author: Swapnil Panchal

Supervisor: Prof. Sergey Ivanov

Scientific Advisor: Mohammad Nour Al Awad

## Problem

A coding-agent workflow has several stages such as repository exploration, implementation, debugging and verification etc. Running every stage on the strongest model costs many tokens and much time. This research project studies whether a decision model can choose the repair model for each task and what that choice costs.

The research topic covers all stages. This semester's first step covers two stages - exploration and repair, with the routing decision made at the boundary between them. Debugging and verification are future work.

## Existing solutions
- [Loc2Repair](https://arxiv.org/abs/2606.30963) ([code](https://github.com/mohammad-nour-alawad/Loc2Repair)): Localization followed by repair on SWE-bench Verified with fixed model pairings.
- [Cost-Effective Repository Exploration](https://arxiv.org/abs/2608.29675): Defines an exploration stage that ends in a file list.
- [Scrouting](https://arxiv.org/abs/2608.04804): A small model explores the repository and a learned router picks the repair model. Its learned router and simply choosing the cheapest fixer with the handoff both solved 159 of 266 tasks.
- [ACRouter](https://arxiv.org/abs/2606.22902): One model chosen for the whole task.
- [SWE-Router](https://arxiv.org/abs/2607.00053): A cheap model runs a few turns and then continues or the strong model restarts from scratch.
- [RSI-Router](https://arxiv.org/abs/2609.34712): A small model predicts the subtask at each step. In its tests, letting the small model judge difficulty directly did worse than random routing.
- [NVIDIA NeMo Switchyard](https://github.com/NVIDIA-NeMo/Switchyard): Switchyard switches between a strong and a cheaper model at every step of an agent run based on tool results.
- [Laya](https://github.com/NandhaKishorM/laya): An open decision model that answers a choice question with probabilities. Used here to pick the repair model.
- Other decision models (Jev, Clef, pplx-decider) answer the same kind of choice question. They were not used here. See [Literature comparison](docs/literature_comparison.md).

Compared with these, this project used one decision per task which is made by an existing decision model (Laya) from a short exploration report without additional model training. It was evaluated against simple and random baselines with all exploration and routing costs counted.

## Contribution
Reused without changes: The Loc2Repair runner (pinned commit 399b4dc) to run mini-swe-agent in a Docker sandbox and to build SWE-bench predictions.

Built in this project:
- Exploration prompt and report checks (configs/explore.yaml, scripts/extract_reports.py)
- Laya client with reply checks, truncation handling and fallback (src/stage_routing/laya_client.py)
- Routing policies, comparison and statistics (policies.py, compare.py, supplementary.py)
- Run watchdog and model gate (scripts/supervise_run.py, pipeline.py)
- One-task pipeline: exploration, Laya decision, repair (src/stage_routing/pipeline.py)
- Patch cleaning for environment files (scripts/clean_patches.py)
- The controlled evaluation itself with baselines, an ablation and a full overhead accounting
- 62 unit tests

## Pilot (20 tasks)
Qwen resolved 16/20 and Gemma 8/20. Every task Gemma solved was also solved by Qwen and a token oracle kept 16/20 with 18.7M tokens against Qwen's 36.3M. The oracle used known outcomes and excluded routing overhead. This suggested that choosing the model per task could save resources which led to the two-stage design. Details: [Pilot Results](docs/pilot_results.md)

## Hypothesis
Laya keeps a resolved rate close to always Qwen while using fewer tokens and less time with exploration and Laya costs included.

Result: Not supported. The tokens and time went down but the resolved rate dropped by 20 percentage points which is a significant loss.

## Method
- 50 SWE-bench Verified tasks, random with seed 2027, separate from the pilot tasks.
- Qwen3.8 and Gemma-4-26B-A4B-it each ran all 50 repairs with the same sandbox and a 1800 s timeout.
- Gemma explored each task (600 s) and wrote a short report. 44 reports were valid. The other 6 tasks went to Qwen by the default fallback.
- Laya chose the repair model from each valid report. The report was used only for this choice and was never passed to the repair agent.
- Policies compared on the same repair outcomes: always Qwen, always Gemma, random, matched random (same number of Gemma tasks as Laya), one-file rule, Laya with report, Laya with issue text only (ablation).
- Metrics: resolved tasks (SWE-bench 4.1.0 harness), tokens, time. Timeouts and empty patches count as unresolved.
- Statistics: paired McNemar test for resolved tasks, paired bootstrap for tokens and time.
- Design frozen before scoring ([decisions](docs/decisions.md), D13). The Laya decisions were hashed before scoring.

## Results (offline policy evaluation, 50 tasks)
Exploration and Laya overhead included.

| # | Policy | Resolved | Tokens (M) | Time (h) |
|---|---|---|---|---|
| 1 | Always Qwen | 38/50 | 101.15 | 10.03 |
| 2 | Always Gemma | 19/50 | 26.37 | 3.41 |
| 3 | Random | 29/50 | 59.48 | 6.98 |
| 4 | Matched random | 29/50 | 71.10 | 5.94 |
| 5 | One-file rule | 28/50 | 67.56 | 7.38 |
| 6 | Laya with report | 28/50 | 58.87 | 6.15 |
| 7 | Laya, issue only (ablation) | 29/50 | 66.17 | 6.67 |
| 8 | Token oracle (bound) | 41/50 | 63.64 | 5.60 |

- Laya with report used 41.8% fewer tokens and 38.7% less execution time than always Qwen, with 20 percentage points lower repair success (McNemar p = 0.0213).
- Post hoc direct comparisons of Laya with report against matched random, issue-only Laya and the one-file rule found no significant difference in resolved tasks, tokens or time.
- In 10,000 repeated matched random draws (post hoc), the draws averaged 25.8 resolved tasks, 53.17M tokens and 5.80 h. Laya's 28 resolved tasks fell within the 95% empirical range of the draws (22 to 30).
- Exploration and routing added 8.27M tokens and 0.70 h without a significant gain over issue-only routing.
- The token oracle uses known repair outcomes and excludes exploration and routing overhead. It reached 41/50 with fewer tokens than always Qwen, which suggests room for better routing between these two models. 

Conclusion: Laya reduced token usage and execution time compared with always Qwen but these results did not show a convincing advantage over simpler routing methods.

![Routing policies on 50 tasks](docs/figures/comparison.svg)

![Repair success versus computational efficiency](docs/figures/tradeoff.svg)

| # | More results | Link |
|---|---|---|
| 1 | Matched random draws (post hoc) | [matched_random.svg](docs/figures/matched_random.svg) |
| 2 | Ablation: report against issue only | [ablation.svg](docs/figures/ablation.svg) |
| 3 | Routing thresholds (post hoc) | [thresholds.svg](docs/figures/thresholds.svg) |
| 4 | Routing decisions, Laya confidence and Threshold curve (post hoc) | [routing_analysis.md](docs/routing_analysis.md) |
| 5 | Routing decision matrix (post hoc) | [decision_matrix.svg](docs/figures/decision_matrix.svg) |

Full tables: [Main results](docs/main_results.md) and [Supplementary results](docs/supplementary_results.md).

## Live demonstration
The full pipeline ran on django__django-13028. The task was deliberately chosen from the tasks that both models solved in the main runs and that had a valid report. The first attempt stopped at the model health gate because one test request took longer than the 10 s limit. In the second attempt, exploration gave a valid report, Laya chose Qwen, the repair finished in 16.6 min and the SWE-bench harness scored it as resolved. The demonstration shows the system working end to end and is separate from the evaluation above. Details: [Run log](docs/run_log.md).

## Constraints
- Models: Qwen3.8 and Gemma-4-26B-A4B-it on the ITMO server, Laya as the decision model (512-token input limit).
- Same sandbox, timeout and scoring for every policy. One run per model and task.
- No paid infrastructure.

## Limitations
- One run per model and task. A demonstration on django__django-11728 showed that exploration can behave differently between runs which changes the report and the routing choice.
- 50 tasks is a small sample.
- The direct comparisons with matched random, issue-only Laya and the one-file rule and the repeated draws were added after the main results were seen.
- The repair prompt included dataset hints when present. This was the same for both models.
- The repair sandbox lacks some project dependencies so agents cannot always run project code.
- Scoring ran locally with SWE-bench 4.1.0 in Docker. Custodian did not allow nested containers.
- The exporter and the harness load the latest dataset revision. At scoring time it matched the pinned revision 78f471bf. At export time only task IDs were checked and no task contents were checked separately.

## Quickstart
Setup used for all runs: Windows 11, WSL2 (Ubuntu 26.04.1), Docker Desktop with WSL integration, Python 3.11.18 (uv).

Install (Loc2Repair at the pinned commit, then this project's locked dependencies):

    mkdir -p ~/nir && cd ~/nir
    git clone https://github.com/mohammad-nour-alawad/Loc2Repair.git loc2repair
    git -C loc2repair checkout 399b4dca53e6dc3e06c4531be3222dc7ec4d4d3f
    git clone https://github.com/Neel-108/stage-aware-routing.git
    cd loc2repair && uv venv --python 3.11 .venv && source .venv/bin/activate
    uv pip install -e ".[dev]"
    uv pip install -r ~/nir/stage-aware-routing/requirements-lock.txt

Offline checks that anyone can run:

    cd ~/nir/stage-aware-routing
    python -m pytest -q
    PYTHONPATH=src python3 benchmarks/supplementary.py --results docs/main_results.json \
      --out-md /tmp/supplementary.md --out-json /tmp/supplementary.json

Live runs need authorized access to the ITMO model and Laya APIs and the dataset preparation and sandbox setup from [Reproduce](docs/reproduce.md) must be done first. Copy .env.example to .env and fill in the empty values. The sandbox settings are already set. github_token is only needed for the dataset export.

    REPAIR_BASE_URL=
    REPAIR_API_KEY=
    LAYA_URL=
    LAYA_API_KEY=
    github_token=

Minimal pipeline run on one task (Docker sandbox required):

    set -a; source .env; set +a
    PYTHONPATH=src python3 -m stage_routing.pipeline \
      --task-file data/main/protocol/tasks/verified_test.jsonl \
      --instance-id django__django-13028 \
      --dataset-root data/main/exported_swebench_verified \
      --out-dir runs/demo/my_run

Full steps, including dataset export, sandbox checks and scoring: [Reproduce](docs/reproduce.md).

## Repository layout
    src/stage_routing/  Laya client, routing policies, comparison, supplementary analyses, one-task pipeline
    benchmarks/         scripts that build the comparison and supplementary tables
    configs/            exploration prompt (explore.yaml)
    scripts/            task selection, export checks, run watchdog, exploration tools, Laya decisions, patch cleaning
    docs/               decisions, run log, reproduce guide, literature review (literature/), task lists, results, image IDs
    tests/              unit tests (synthetic data, no network)
    requirements.txt, requirements-lock.txt, .env.example, pytest.ini
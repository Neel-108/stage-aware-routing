# Stage-Aware Model Routing for Coding Agents

ITMO University, Master's research project (NIR), Semester 1, 2026/27.

Author: Swapnil Panchal

Supervisor: Sergey V. Ivanov, PhD, Associate Professor

Scientific Advisor: Mohammad Nour Al Awad, PhD

[Technical report](docs/report/Stage-Aware_Routing_Technical_Report.pdf) · [Presentation](docs/presentation/Stage-Aware_Routing_Presentation.pdf)

## Contents
1. [Problem](#problem)
2. [Existing solutions](#existing-solutions)
3. [Contribution](#contribution)
4. [Pilot (20 tasks)](#pilot-20-tasks)
5. [Hypothesis](#hypothesis)
6. [Method](#method)
7. [Results (offline policy evaluation, 50 tasks)](#results-offline-policy-evaluation-50-tasks)
8. [Routing analyses (post hoc)](#routing-analyses-post-hoc)
9. [Live demonstration](#live-demonstration)
10. [Constraints](#constraints)
11. [Limitations](#limitations)
12. [Data availability](#data-availability)
13. [Future work](#future-work)
14. [Quickstart](#quickstart)
15. [Repository layout](#repository-layout)
16. [Citation](#citation)
17. [Acknowledgements](#acknowledgements)
18. [Contact](#contact)
19. [License](#license)

## Problem

A coding-agent workflow has several stages: repository exploration, implementation, debugging and verification. Running every stage on the strongest model costs many tokens and much time. This research project studies whether a decision model can choose the repair model for each task and what that choice costs.

The research topic covers all stages. This semester's first step covers two of them, exploration and repair, with the routing decision made at the boundary between them. Debugging and verification are future work.

## Existing solutions
- [Loc2Repair](https://arxiv.org/abs/2606.30963) ([code](https://github.com/mohammad-nour-alawad/Loc2Repair)): Localization followed by repair on SWE-bench Verified with fixed model pairings.
- [Cost-Effective Repository Exploration](https://arxiv.org/abs/2608.29675): Defines an exploration stage that ends in a file list.
- [Scrouting](https://arxiv.org/abs/2608.04804): A small model explores the repository and a learned router picks the repair model. Its learned router and simply choosing the cheapest fixer with the handoff both solved 159 of 266 tasks.
- [ACRouter](https://arxiv.org/abs/2606.22902): One model chosen for the whole task.
- [SWE-Router](https://arxiv.org/abs/2607.00053): A cheap model runs a few turns and then continues or the strong model restarts from scratch.
- [RSI-Router](https://arxiv.org/abs/2609.34712): A small model predicts the subtask at each step. In its tests, letting the small model judge difficulty directly did worse than random routing.
- [NVIDIA NeMo Switchyard](https://github.com/NVIDIA-NeMo/Switchyard): Chooses a model for each LLM call during an agent run, using the tool-result history to estimate the current stage.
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
Laya keeps a resolved rate close to always Qwen while using fewer tokens and less time with exploration and Laya costs included, and does better than random routing that sends the same number of tasks to Gemma.

Result: Not supported. The tokens and time went down but the resolved rate dropped by 20 percentage points which is a significant loss. Laya also showed no convincing advantage over matched random routing.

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

| Sr. No. | Policy | Resolved | Tokens (M) | Time (h) |
|---|---|---|---|---|
| 1. | Always Qwen | 38/50 | 101.15 | 10.03 |
| 2. | Always Gemma | 19/50 | 26.37 | 3.41 |
| 3. | Random | 29/50 | 59.48 | 6.98 |
| 4. | Matched random | 29/50 | 71.10 | 5.94 |
| 5. | One-file rule | 28/50 | 67.56 | 7.38 |
| 6. | Laya with report | 28/50 | 58.87 | 6.15 |
| 7. | Laya, issue only (ablation) | 29/50 | 66.17 | 6.67 |
| 8. | Token oracle (bound) | 41/50 | 63.64 | 5.60 |
| 9. | Time oracle (bound) | 41/50 | 66.31 | 5.43 |

- Laya with report used 41.8% fewer tokens and 38.7% less execution time than always Qwen, with 20 percentage points lower repair success (McNemar p = 0.0213).
- Post hoc direct comparisons of Laya with report against matched random, issue-only Laya and the one-file rule found no significant difference in resolved tasks, tokens or time.
- In 10,000 repeated matched random draws (post hoc), the draws averaged 25.8 resolved tasks, 53.17M tokens and 5.80 h. Laya's 28 resolved tasks fell within the 95% empirical range of the draws (22 to 30).
- Exploration and routing added 8.27M tokens and 0.70 h without a significant gain over issue-only routing.
- The two oracles use known repair outcomes and exclude exploration and routing overhead. Both reached 41/50 with fewer tokens than always Qwen, which suggests room for better routing between these two models.

Conclusion: Laya reduced token usage and execution time compared with always Qwen but these results did not show a convincing advantage over simpler routing methods.

![Routing policies on 50 tasks](docs/figures/comparison.svg)

![Simplified routing decision matrix, Laya with report](docs/figures/decision_matrix_simple.svg)

| Sr. No. | More results | Link |
|---|---|---|
| 1. | Matched random draws (post hoc) | [matched_random.svg](docs/figures/matched_random.svg) |
| 2. | Ablation: report against issue only | [ablation.svg](docs/figures/ablation.svg) |
| 3. | Routing thresholds (post hoc) | [thresholds.svg](docs/figures/thresholds.svg) |
| 4. | Routing decisions, Laya confidence and Threshold curve (post hoc) | [routing_analysis.md](docs/routing_analysis.md) |
| 5. | Routing decision matrix (post hoc) | [decision_matrix.svg](docs/figures/decision_matrix.svg) |
| 6  | Repair success against tokens and time (one point per policy) | [tradeoff.svg](docs/figures/tradeoff.svg) |

Full tables: [Main results](docs/main_results.md) and [Supplementary results](docs/supplementary_results.md).

## Routing analyses (post hoc)
These analyses were added after the main results. They use only the recorded results and decisions.
- All 13 tasks lost by Laya's routing were sent to Gemma although only Qwen solved them. Choosing Qwen lost no task.
- Laya's probability for Gemma stayed between 0.396 and 0.709 (median 0.518). The probability for the chosen model was between 0.50 and 0.55 in 24 of the 44 report-based decisions, and no clear link between higher confidence and fewer routing errors was observed.
- A Gemma threshold of 0.64 would have resolved 37/50 with 85.91M tokens and 9.13 h, about 15% fewer tokens and 9% less time than always Qwen. It was found on the same 50 tasks and needs validation on new tasks.

Details: [Routing analysis](docs/routing_analysis.md).

## Live demonstration
The full pipeline was run live on two tasks. Both runs are separate from the evaluation above. Details: [Run log](docs/run_log.md).
- django__django-11728 was chosen first by a fixed rule (the first main task on which neither model had timed out). Exploration gave a valid report, Laya chose Gemma and the repair timed out.
- django__django-13028 was then deliberately chosen from the tasks that both models solved in the main runs and that had a valid report. The first attempt stopped at the model health gate because one test request took longer than the 10 s limit. In the second attempt, exploration gave a valid report, Laya chose Qwen, the repair finished in 16.6 min and the SWE-bench harness scored it as resolved. This demonstration shows the system working end to end.

## Constraints
- Models: Qwen3.8 and Gemma-4-26B-A4B-it on the ITMO server, Laya as the decision model (512-token input limit).
- Same sandbox, timeout and scoring for every policy. One run per model and task.
- No paid infrastructure.

## Limitations
- One run per model and task, so run-to-run variance was not measured. The django__django-11728 demonstration showed that exploration can behave differently between runs, which changes the report and the routing choice.
- 50 tasks is a small sample, and 28 of them come from Django.
- Exploration was read-only by instruction only. Repository changes were detected afterwards but not prevented.
- The direct comparisons with matched random, issue-only Laya and the one-file rule, the repeated draws and the threshold analysis were added after the main results were seen and use the same 50 tasks.
- The repair prompt included dataset hints when present. This was the same for both models.
- The repair sandbox lacks some project dependencies so agents cannot always run project code.
- Scoring ran locally with SWE-bench 4.1.0 in Docker. Custodian did not allow nested containers.
- The exporter and the harness load the latest dataset revision. At scoring time it matched the pinned revision 78f471bf. At export time only task IDs were checked and no task contents were checked separately.

## Data availability
Committed in this repository: The task lists, the per-task policy results ([main_results.json](docs/main_results.json)), the supplementary results, the routing analysis outputs and all figures. All figures and both routing analysis files were reproduced byte for byte with the commands in [Reproduce](docs/reproduce.md), section 6k. 

Experimental inputs, published with permission: the repair run summaries and the SWE-bench scoring reports (runs/main/), the exploration reports and both Laya decision files (data/main/explore/). Their SHA-256 hashes are in [data_sha256.txt](docs/data_sha256.txt). The policy comparison and the supplementary analyses were reproduced byte for byte from these files ([Reproduce](docs/reproduce.md), section 6l)

## Future work
The next stage will study structured exploration reports, execution signals and dynamic model routing during execution instead of a single decision per task and prepare a scientific publication.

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

The figure and routing analysis check is in [Reproduce](docs/reproduce.md), section 6k. The routing analysis part needs the two Laya decision files (see [Data availability](#data-availability)).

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
```text
stage-aware-routing/
├── src/stage_routing/       # Laya client, routing policies, comparison, live pipeline
├── benchmarks/              # Builds the result tables, analyses and figures
├── configs/                 # Exploration prompt
├── scripts/                 # Task selection, watchdog, exploration and Laya tools, patch cleaning
├── tests/                   # Unit tests (synthetic data, run offline)
├── docs/                    # Architecture, decisions, reproduce guide, run log, results
│   ├── figures/             # Result figures
│   ├── literature/          # Initial proposal and literature review
│   ├── report/              # Technical report
│   └── presentation/        # Presentation
├── data/main/explore/       # Published exploration reports and Laya decisions
└── runs/main/               # Published repair runs and SWE-bench scoring reports
```

## Citation
Swapnil Panchal. Stage-Aware Model Routing for Coding Agents. Master's research project (NIR), ITMO University, 2026. https://github.com/Neel-108/stage-aware-routing

## Acknowledgements
Thanks to Prof. Sergey Ivanov (supervisor) and Mohammad Nour Al Awad (scientific advisor) for their guidance and for access to the ITMO-hosted models and Laya. 
This project builds on [Loc2Repair](https://github.com/mohammad-nour-alawad/Loc2Repair), [mini-SWE-agent](https://mini-swe-agent.com), [SWE-bench](https://www.swebench.com) and [Laya](https://github.com/NandhaKishorM/laya).

## Contact
GitHub: [Neel-108](https://github.com/Neel-108)

## Licence
The code is released under the [MIT License](LICENSE).

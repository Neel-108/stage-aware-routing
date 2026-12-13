# Architecture

## Overview
The system has two parts.
- The offline evaluation used finished repair runs of both models on 50 tasks, the exploration reports and the Laya decisions, and compared routing policies on them.
- The live pipeline (src/stage_routing/pipeline.py) runs the same steps on one task from start to end: exploration, Laya decision, repair.

Both parts use the same exploration prompt, report checks, Laya client and repair settings. The exploration report is used only to choose the repair model. It is never passed to the repair agent.

### Live pipeline

```mermaid
flowchart TD
    T["SWE-bench task"] --> S["Sanitized task<br/>no test names, no hints"]
    subgraph S1["Stage 1: exploration"]
        G1["Health gate<br/>Gemma"] --> E["Gemma exploration<br/>600 s, read-only prompt"]
        E --> C{"Valid report?"}
    end
    S --> G1
    subgraph R["Routing"]
        L["Laya decision"]
        F["Qwen fallback"]
        M["Chosen repair model"]
    end
    C -- "yes" --> L
    C -- "no" --> F
    L -- "usable answer" --> M
    L -- "no usable answer" --> F
    F --> M
    subgraph S2["Stage 2: repair"]
        G2["Health gate<br/>chosen model"] --> P["Repair on the original task<br/>1800 s"]
        P --> X["Patch"]
    end
    M --> G2
    X -. "separate step" .-> SC["SWE-bench harness score"]

    classDef explore fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef route fill:#ede9fe,stroke:#7c3aed,color:#4c1d95
    classDef repair fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef fallback fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef score fill:#f3f4f6,stroke:#6b7280,color:#111827
    class T,S,G1,E,C explore
    class L,M route
    class F fallback
    class G2,P,X repair
    class SC score
```

### Offline evaluation

```mermaid
flowchart TD
    T["50 SWE-bench Verified tasks<br/>seed 2027"] --> Q["Qwen repair runs"]
    T --> GR["Gemma repair runs"]
    T --> EX["Gemma exploration reports"]
    Q --> SC["SWE-bench scoring"]
    GR --> SC
    EX --> LD["Laya decisions<br/>with exploration report"]
    T --> LI["Laya decisions<br/>with issue text only"]
    LI --> P
    SC --> O["Repair outcomes, tokens, time"]
    LD --> P["Routing policies<br/>fixed, random, matched random,<br/>one-file rule, Laya"]
    EX --> P
    O --> CMP["Offline policy comparison<br/>overhead included"]
    P --> CMP
    CMP --> ST["McNemar test and paired bootstrap"]
    CMP --> SUP["Post hoc analyses<br/>10,000 matched random draws"]

    classDef data fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef route fill:#ede9fe,stroke:#7c3aed,color:#4c1d95
    classDef result fill:#dcfce7,stroke:#16a34a,color:#14532d
    class T,Q,GR,EX,SC,O data
    class LD,LI,P route
    class CMP,ST,SUP result
```

## Components
| File | Job |
|---|---|
| scripts/make_explore_tasks.py | Copies the task file for exploration and empties the test names (fail_to_pass, pass_to_pass) and dataset hints (hints_text). Stops if a task holds a reference patch. |
| configs/explore.yaml | Exploration prompt: inspect only, no file changes, report with five headings (Bug, Relevant files, Possible cause, Estimated difficulty, Uncertainties), target of 120 to 200 words. |
| scripts/extract_reports.py | Reads each exploration run and checks the report. Valid only if the run finished, the agent submitted the report, the repository did not change, all five headings are present in order and not empty, the report has at most 250 words, the difficulty is easy, medium or hard, and at least one listed file exists. No minimum length is enforced. |
| src/stage_routing/laya_client.py | Sends the report to Laya with a fixed question and fixed criteria, checks the reply and records every attempt. |
| scripts/run_laya_decisions.py | Asks Laya for every main task twice: with the report (valid reports only) and with the issue text only (ablation). |
| scripts/supervise_run.py | Watchdog for agent runs. Stops a run if the model server fails 3 checks in a row (one check every 60 s) or a result row has zero or missing agent steps. |
| src/stage_routing/pipeline.py | Live one-task pipeline with a model health gate before exploration and before repair. |
| scripts/clean_patches.py | Removes only new environment files on the D7 list from repair patches. Writes cleaned copies and never changes the original run file. |
| src/stage_routing/policies.py | Turns decisions into a model per task for each routing policy. |
| src/stage_routing/compare.py | Builds the comparison table and statistics from repair outcomes, scores and overhead. |
| src/stage_routing/supplementary.py | Post hoc analyses: direct paired comparisons and repeated matched random draws. |
| benchmarks/ | Command-line wrappers for compare.py and supplementary.py. |

## Read-only exploration
The exploration prompt tells the agent not to create, edit, move or delete any file. The agent works on a throwaway copy of the repository. After the run, any change left in the repository is detected from the workspace diff, and the report is marked invalid.

## Laya decision
- Question: "Which model should repair this bug?" with one criterion text for gemma-4 and one for qwen3.8. Both are fixed by D13.
- A reply is used only if its fields are complete and the probabilities sum to 1 within 0.01.
- Laya's input limit is 512 tokens. If a reply is truncated, the report is shortened once, keeping all five headings, and sent again.
- Up to 3 failed calls are allowed in total. The retry after shortening is separate from these.
- After 3 failed calls, or if the shortened report is still truncated, the task falls back to Qwen.

## Fallback rules
| Case | Model |
|---|---|
| Exploration report invalid (for example, the repository changed) | Qwen |
| Laya gave no usable answer | Qwen |
| Laya answered | Laya's choice |

## Routing policies
| Policy | How a task gets its model |
|---|---|
| Always Qwen, always Gemma | Same model for all tasks |
| Random | Coin flip per task (seed 2028) |
| Matched random | Exactly as many Gemma tasks as Laya chose, picked at random (seed 2028) |
| One-file rule | Gemma if the valid report names exactly one existing file, otherwise Qwen |
| Laya with report | Laya's choice, Qwen on fallback |
| Laya, issue only | Laya's choice from the issue text, Qwen on fallback |
| Token oracle (bound) | Known outcomes: the model that solved the task, the one with fewer tokens if both did, the run with fewer tokens if neither did |
| Time oracle (bound) | Same as the token oracle, using run time instead of tokens |

## Cost accounting
- Repair tokens and time come from each repair run.
- Policies that use the report also pay the exploration cost. Laya policies also pay for every Laya call, including failed ones.
- A missing value stays missing and is reported as missing.

## Live pipeline steps
1. Check that the output folder is new, the task appears once, and the API and sandbox settings are set.
2. Make the sanitized task.
3. Health gate for Gemma: 3 short prompts, each answered correctly within 10 s.
4. Gemma exploration under the watchdog, then report checks.
5. Laya decision, or Qwen if the report is invalid.
6. Health gate for the chosen model.
7. Repair under the watchdog, on the original task row.
8. Every step is written to summary.json.

The pipeline stops on a failed gate, a watchdog stop or a failed report extraction, and keeps all files written so far. Scoring is a separate step after the pipeline.

## Sandbox
Agent runs use the Loc2Repair runner with its Docker sandbox. The pipeline refuses to start unless the sandbox mode is docker, the image is loc2repair-sandbox:latest and the network is bridge. The recorded sandbox settings were a non-root user, a read-only root filesystem, all Linux capabilities dropped, 2 CPUs, 4 GB memory and a limit of 512 processes. Each run works on a throwaway copy of the repository. The Laya and GitHub keys are removed from the agent environment.

## Scoring
- Predictions are built with Loc2Repair's build-harness-predictions. Timeouts and empty patches are left out and count as unresolved (D8).
- Scoring uses the SWE-bench 4.1.0 harness. The dataset revision 78f471bf was verified before scoring. The image IDs used are in docs/images.tsv.
- Statistics: exact McNemar test for resolved tasks, paired bootstrap (10,000 resamples, seed 2029) for tokens and time.

## Reused from Loc2Repair
The runner (run-baseline), the Docker sandbox and build-harness-predictions, at pinned commit 399b4dc, without changes.

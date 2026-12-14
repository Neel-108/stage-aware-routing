# Literature comparison

Facts come from the sources as summarized in the [literature review](literature/NIR_Literature_Review_Swapnil.pdf) with Scrouting and Switchyard checked again against their original pages. Numbers are as reported by each source and were not reproduced here. They cannot be compared directly with each other or with this project because the datasets, models, budgets and metrics differ.

| Work | What is routed | When the choice is made | What the router sees | How it decides | Reported result (benchmark) | Relation to this project |
|---|---|---|---|---|---|---|
| [Loc2Repair](https://arxiv.org/abs/2606.30963) | Fixed pairing of localizer and repair model | Before the run, by design | Not a router | Static pairing | +4.3 and +4.5 percentage points in resolved rate (pooled) with small localizers (SWE-bench Verified, 500 tasks) | Source of the runner and the stage split |
| [Cost-Effective Repository Exploration](https://arxiv.org/abs/2608.29675) | Exploration stage only | Not a router | Not a router | Not a router | Qwen3-Coder: 88.4% fewer tokens, 34.1% lower API-equivalent cost (IssueLoc-Bench, SWE-derived arm) | Defines the exploration stage and its handoff |
| [Scrouting](https://arxiv.org/abs/2608.04804) | Repair model after exploration | Once, after exploration | Hidden states of the exploring model and the issue text | Learned router. The exploration handoff is passed to the repair model | Learned router and cheapest fixer with the handoff both solved 159 of 266 tasks (SWE-bench Pro, Python subset) | Closest setting. Here the report is used only to choose the model and is never passed to the repair agent |
| [ACRouter](https://arxiv.org/abs/2606.22902) | Whole task | Once, before the run | Task prompt, metadata, similar past tasks | Fine-tuned small model with a prior and a vote over similar tasks | AvgPerf 49.98% in distribution, 62.50% out of distribution (CodeRouterBench) | Task-level choice but trained on past tasks |
| [SWE-Router](https://arxiv.org/abs/2607.00053) | Whole task with one escalation | After a few cheap-model turns | Partial trajectory | Trained value head | Route-AUC 0.780 against 0.627 at K=0 (SWE-bench Verified, held-out slice of 100) | Strong model restarts from scratch, no stage handoff |
| [RSI-Router](https://arxiv.org/abs/2609.34712) | Subtask at each step | Every step | User query, last steps, previous prediction | Small model predicts the subtask, fixed model per subtask | About 48.3% of the large-only cost. Letting the small model judge difficulty did worse than random routing (ALFWorld, ScienceWorld, WebShop, SWE-bench Verified, Terminal-Bench 2.0) | Per-step routing. Shows a similar difficulty in outperforming random routing, in a different setup |
| [NVIDIA NeMo Switchyard](https://github.com/NVIDIA-NeMo/Switchyard) (stage router) | Each LLM call in an agent run | Every call | Tool-result history, used to estimate the current stage | Heuristic score with an optional LLM classifier | Vendor-reported results, for example 72.86% accuracy with 22.6% cost savings (DeepSWE v1.1) | Chooses models during the run. This project makes one choice at the exploration and repair boundary |
| [Laya](https://github.com/NandhaKishorM/laya) | Not a router | Not a router | Text and a choice question | Decision model, one forward pass | 0.766 accuracy against 0.362 for the base model (authors' typed-decisions benchmark) | Used here as the decision model |
| This project | Repair model for the whole repair stage | Once, at the exploration and repair boundary | Short exploration report | Laya with fixed criteria, no additional model training | 28/50 resolved, 10 fewer than always Qwen, with 41.8% fewer tokens and 38.7% less execution time. No clear advantage over matched random (SWE-bench Verified, 50 tasks) | |


## Other decision models considered

Laya was recommended by the advisor who also provided access to it on the ITMO server. Other decision models from the literature review were not used:

| Model | Key facts from the review | Why not used |
|---|---|---|
| Jev (TypeSafe AI) | Closed model, vendor-run evaluation only, paid API | Outside the approved project scope and budget |
| Clef and Clef-Flash (Cloudflare) | 27B and 9B, Apache 2.0, median latency 209.3 ms and 38.8 ms (vendor measurements) | Outside the approved project scope. No access and paid API usage was outside the project budget. |
| pplx-decider-v1-27b (Perplexity) | Fine-tuned from Qwen3.8-27B, about 49 GiB of GPU memory for weights | Outside the approved project scope. No access and paid API usage was outside the project budget. |
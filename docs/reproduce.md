# Reproducing the pilot and the main experiment

Commands as used for the pilot and the main experiment. Paths assume ~/nir/loc2repair and ~/nir/stage-aware-routing.
Loc2Repair runs its commands from its own folder, so every path passed to it is absolute.
Pinned dataset revision: 78f471bf655a3137b2e8a75af1501690ec009ec3.

Sections 1, 2 and 4 each run in their own bash process. A failed check stops that section and leaves the terminal open.

## 1. Setup

```bash
mkdir -p ~/nir && cd ~/nir
git clone https://github.com/mohammad-nour-alawad/Loc2Repair.git loc2repair
git -C loc2repair checkout 399b4dca53e6dc3e06c4531be3222dc7ec4d4d3f
git clone https://github.com/Neel-108/stage-aware-routing.git stage-aware-routing
cd ~/nir/loc2repair && uv venv --python 3.11 .venv
```

Install, check versions against the recorded environment, then build the sandbox image:

```bash
bash <<'BASH'
set -eo pipefail
cd "$HOME/nir/loc2repair"
source .venv/bin/activate
set -u

uv pip install -e ".[dev]"
uv pip install -r "$HOME/nir/stage-aware-routing/requirements-lock.txt"

if ! uv pip freeze | grep -v '^-e ' | diff -q - "$HOME/nir/stage-aware-routing/requirements-lock.txt"; then
    echo "STOP: Installed dependencies differ from the recorded environment."
    exit 1
fi

echo "Dependencies verified."
bash ./scripts/build_sandbox_image.sh loc2repair-sandbox:latest
BASH
```

Settings:

```bash
cd ~/nir/stage-aware-routing
cp .env.example .env      # fill in keys and endpoints
chmod 600 .env
```

## 2. Dataset check, task selection and export

The export folder must not contain an earlier export, because the manifest is appended. The block stops if it does. Existing data is never deleted.

```bash
bash <<'BASH'
set -eo pipefail
source "$HOME/nir/loc2repair/.venv/bin/activate"
set -u
cd "$HOME/nir/stage-aware-routing"

OUT="$HOME/nir/stage-aware-routing/data/pilot/exported_swebench_verified"
if [ -e "$OUT" ] && [ ! -d "$OUT" ]; then
    echo "STOP: Export path exists but is not a directory."
    exit 1
fi

if [ -d "$OUT" ] && [ -n "$(find "$OUT" -mindepth 1 -print -quit)" ]; then
    echo "STOP: Export folder contains existing data. Use a new folder."
    exit 1
fi

python3 - <<'PY'
from huggingface_hub import HfApi
expected = "78f471bf655a3137b2e8a75af1501690ec009ec3"
actual = HfApi().dataset_info("SWE-bench/SWE-bench_Verified").sha
if actual != expected:
    raise SystemExit(f"STOP: Dataset revision mismatch: {actual}")
print("Dataset revision verified.")
PY

python3 scripts/select_pilot.py --revision 78f471bf655a3137b2e8a75af1501690ec009ec3

indices=$(python3 - <<'PY'
import json
tasks = json.load(open("docs/pilot_tasks.json"))["tasks"]
assert len(tasks) == 20
assert len({t["index"] for t in tasks}) == 20
print(" ".join(str(t["index"]) for t in tasks))
PY
)

github_token=$(grep '^github_token=' .env | cut -d= -f2-)
export github_token
trap 'unset github_token' EXIT

for i in $indices; do
    loc2repair export-verified --split test --start-index "$i" --limit 1 \
      --append-manifest --out-root "$OUT"
done
unset github_token

python3 scripts/check_pilot_export.py

loc2repair prepare --dataset-root "$OUT" \
  --out-root "$HOME/nir/stage-aware-routing/data/pilot/protocol" \
  --split-name verified_test

echo "Dataset preparation completed."
BASH
```

## 3. Repair runs (ITMO VPN on)

Load settings, then remove credentials the repair runs do not need:

```bash
source ~/nir/loc2repair/.venv/bin/activate
cd ~/nir/stage-aware-routing
set -a; source .env; set +a
unset github_token LAYA_URL LAYA_API_KEY
```

The test lines stop the run unless the Docker sandbox and the intended model are set. Without LOC_REPAIR_SANDBOX_MODE=docker, Loc2Repair runs agent commands directly on the host.

### 3a. Qwen3.8

```bash
export REPAIR_MODEL=qwen3.8
test "$LOC_REPAIR_SANDBOX_MODE" = docker && \
test "$LOC_REPAIR_SANDBOX_IMAGE" = loc2repair-sandbox:latest && \
test "$LOC_REPAIR_SANDBOX_NETWORK" = bridge && \
test "$REPAIR_MODEL" = qwen3.8 && \
loc2repair run-baseline \
  --task-file "$HOME/nir/stage-aware-routing/data/pilot/protocol/tasks/verified_test.jsonl" \
  --dataset-root "$HOME/nir/stage-aware-routing/data/pilot/exported_swebench_verified" \
  --runs-dir "$HOME/nir/stage-aware-routing/runs/pilot/qwen38/baseline" \
  --out "$HOME/nir/stage-aware-routing/runs/pilot/qwen38/baseline/baseline.jsonl" \
  --workers 1 --timeout 1800 --resume \
  || { echo "BLOCKED or FAILED"; false; }
```

### 3b. Gemma-4-26B-A4B-it

```bash
export REPAIR_MODEL=gemma-4-26B-A4B-it
test "$LOC_REPAIR_SANDBOX_MODE" = docker && \
test "$LOC_REPAIR_SANDBOX_IMAGE" = loc2repair-sandbox:latest && \
test "$LOC_REPAIR_SANDBOX_NETWORK" = bridge && \
test "$REPAIR_MODEL" = gemma-4-26B-A4B-it && \
loc2repair run-baseline \
  --task-file "$HOME/nir/stage-aware-routing/data/pilot/protocol/tasks/verified_test.jsonl" \
  --dataset-root "$HOME/nir/stage-aware-routing/data/pilot/exported_swebench_verified" \
  --runs-dir "$HOME/nir/stage-aware-routing/runs/pilot/gemma4/baseline" \
  --out "$HOME/nir/stage-aware-routing/runs/pilot/gemma4/baseline/baseline.jsonl" \
  --workers 1 --timeout 1800 --resume \
  || { echo "BLOCKED or FAILED"; false; }
```

## 4. Scoring (VPN off, no credentials needed, new terminal)

Build the harness inputs, check the dataset revision and every required image, then score. The harness's own image pull failed silently on this setup, so images are pulled and checked by name first.

```bash
bash <<'BASH'
set -eo pipefail
source "$HOME/nir/loc2repair/.venv/bin/activate"
set -u
cd "$HOME/nir/stage-aware-routing"

python3 - <<'PY'
from huggingface_hub import HfApi
expected = "78f471bf655a3137b2e8a75af1501690ec009ec3"
actual = HfApi().dataset_info("SWE-bench/SWE-bench_Verified").sha
if actual != expected:
    raise SystemExit(f"STOP: Dataset revision mismatch: {actual}")
print("Dataset revision verified.")
PY

HARNESS="$HOME/nir/stage-aware-routing/runs/pilot/harness"
mkdir -p "$HARNESS"

loc2repair build-harness-predictions \
  --runs-dir "$HOME/nir/stage-aware-routing/runs/pilot/qwen38/baseline" \
  --out "$HARNESS/qwen38.predictions.jsonl" \
  --model-name-or-path qwen3.8

loc2repair build-harness-predictions \
  --runs-dir "$HOME/nir/stage-aware-routing/runs/pilot/gemma4/baseline" \
  --out "$HARNESS/gemma4.predictions.jsonl" \
  --model-name-or-path gemma-4-26B-A4B-it

ids=$(python3 - <<'PY'
import json
tasks = json.load(open("docs/pilot_tasks.json"))["tasks"]
ids = [t["instance_id"] for t in tasks]
assert len(ids) == 20
assert len(set(ids)) == 20
print(" ".join(ids))
PY
)

cd "$HOME/nir/stage-aware-routing/runs/pilot/harness"
test -s qwen38.predictions.jsonl
test -s gemma4.predictions.jsonl

for id in $ids; do
    img="swebench/sweb.eval.x86_64.${id//__/_1776_}:latest"
    docker pull -q "$img" >/dev/null
    docker image inspect "$img" >/dev/null
done
echo "All 20 required Docker images verified."

python -m swebench.harness.run_evaluation --dataset_name SWE-bench/SWE-bench_Verified \
  --split test --predictions_path qwen38.predictions.jsonl --max_workers 1 \
  --cache_level env --clean false --run_id pilot-qwen38

python -m swebench.harness.run_evaluation --dataset_name SWE-bench/SWE-bench_Verified \
  --split test --predictions_path gemma4.predictions.jsonl --max_workers 1 \
  --cache_level env --clean false --run_id pilot-gemma4
BASH
```

Runs that timed out are not scored and count as unresolved (decision D8).

## 5. Results

```bash
cd ~/nir/stage-aware-routing
python3 scripts/pilot_results.py     # writes docs/pilot_results.md
```

## 6. Main experiment

Every script here refuses to overwrite existing outputs. To reproduce next to the existing results, use new output paths.

Same environment and safety settings as sections 1 to 4. New in the main experiment: a pre-run gate (D11), a run watchdog (D12) and exploration (D13).

### 6a. Task selection (committed as docs/main_tasks.json)

```bash
python3 scripts/select_pilot.py --seed 2027 --n 50 \
  --revision 78f471bf655a3137b2e8a75af1501690ec009ec3 \
  --exclude docs/pilot_tasks.json --out /tmp/main_check.json
cmp /tmp/main_check.json docs/main_tasks.json && echo "IDENTICAL"
```

### 6b. Export and prepare

Same block as section 2, with data/main/exported_swebench_verified and data/main/protocol, the indices read from docs/main_tasks.json, and this check:

```bash
python3 scripts/check_pilot_export.py --tasks docs/main_tasks.json \
  --manifest $HOME/nir/stage-aware-routing/data/main/exported_swebench_verified/manifest.jsonl
```

### 6c. Repair runs (one model per run, new folder each time)

Before each run, the gate (D11) sends 3 short probes to the model and stops the run if any reply takes more than 10 s or is wrong. The run itself goes through the watchdog:

```bash
RUN="$HOME/nir/stage-aware-routing/runs/main/gemma4/baseline_r2"   # or runs/main/qwen38/baseline_r2 with REPAIR_MODEL=qwen3.8
python3 scripts/supervise_run.py --out "$RUN/baseline.jsonl" --tasks docs/main_tasks.json -- \
  loc2repair run-baseline \
  --task-file $HOME/nir/stage-aware-routing/data/main/protocol/tasks/verified_test.jsonl \
  --dataset-root $HOME/nir/stage-aware-routing/data/main/exported_swebench_verified \
  --runs-dir "$RUN" --out "$RUN/baseline.jsonl" \
  --workers 1 --timeout 1800 --resume </dev/null
```

### 6d. Exploration (D13)

```bash
python3 scripts/make_explore_tasks.py --tasks-in IN_TASKS.jsonl --tasks-out OUT_TASKS.jsonl
export REPAIR_MODEL=gemma-4-26B-A4B-it REPAIR_EXPLORE_CONFIG="$(cat configs/explore.yaml)"
TEMPLATE='cd "{workspace}" && printf "%s" "$REPAIR_EXPLORE_CONFIG" > /tmp/explore.yaml && OPENAI_BASE_URL="${{REPAIR_BASE_URL:-${{OPENAI_BASE_URL:-$LLM_BASE_URL}}}}" OPENAI_API_KEY="${{REPAIR_API_KEY:-${{OPENAI_API_KEY:-$LLM_API_KEY}}}}" mini --exit-immediately -y -c /tmp/explore.yaml -t {q_repair_prompt} -m "$REPAIR_MODEL"'
python3 scripts/supervise_run.py --out "$RUN/baseline.jsonl" --tasks TASK_LIST.json -- \
  loc2repair run-baseline --task-file OUT_TASKS.jsonl --dataset-root DATASET_ROOT \
  --runs-dir "$RUN" --out "$RUN/baseline.jsonl" --workers 1 --timeout 600 \
  --repair-cmd-template "$TEMPLATE" </dev/null
python3 scripts/extract_reports.py --run-dir "$RUN" --tasks OUT_TASKS.jsonl --dataset-root DATASET_ROOT --out reports.jsonl
```

Run on all 50 main tasks on 5 Dec: 44 valid reports (run log).

### 6e. Laya decisions (ITMO VPN on)

The script reads LAYA_URL and LAYA_API_KEY from the environment.

```bash
cd ~/nir/stage-aware-routing
set -a; source .env; set +a
unset github_token
python3 scripts/run_laya_decisions.py --task-list docs/main_tasks.json \
  --tasks data/main/explore/tasks.jsonl --reports data/main/explore/reports.jsonl \
  --out-report data/main/explore/laya_report.jsonl --out-issue data/main/explore/laya_issue.jsonl </dev/null
sha256sum data/main/explore/reports.jsonl data/main/explore/laya_report.jsonl data/main/explore/laya_issue.jsonl
```

Tasks without a valid report are skipped and fall back to Qwen. The hashes were recorded in the run log before scoring.

### 6f. D7 cleaning

```bash
python3 scripts/clean_patches.py --run runs/main/qwen38/baseline_r2/baseline.jsonl \
  --out data/main/scoring/qwen_d7.jsonl --removed data/main/scoring/qwen_d7_removed.json
python3 scripts/clean_patches.py --run runs/main/gemma4/baseline_r2/baseline.jsonl \
  --out data/main/scoring/gemma_d7.jsonl --removed data/main/scoring/gemma_d7_removed.json
```

Only Gemma sympy__sympy-24066 changed (D13a).

### 6g. Scoring (VPN off, new terminal)

Timeouts and empty patches from runs that finished normally are left out by build-harness-predictions and count as unresolved (D8). Harness errors or other infrastructure failures are investigated under D12 before any task is excluded. For a fresh reproduction, change H and D to new folders.

```bash
bash <<'BASH'
set -eo pipefail
source "$HOME/nir/loc2repair/.venv/bin/activate"
set -u
cd "$HOME/nir/stage-aware-routing"

python3 -c "import importlib.metadata as m; v = m.version('swebench'); assert v == '4.1.0', v" </dev/null
test "$(git -C "$HOME/nir/loc2repair" rev-parse HEAD </dev/null)" = "399b4dca53e6dc3e06c4531be3222dc7ec4d4d3f"
test -z "$(git -C "$HOME/nir/loc2repair" status --porcelain --untracked-files=no </dev/null)"
python3 - <<'PY'
from huggingface_hub import HfApi
expected = "78f471bf655a3137b2e8a75af1501690ec009ec3"
actual = HfApi().dataset_info("SWE-bench/SWE-bench_Verified").sha
if actual != expected:
    raise SystemExit(f"STOP: Dataset revision mismatch: {actual}")
print("Dataset revision verified.")
PY

H="$HOME/nir/stage-aware-routing/runs/main/harness"
D="$HOME/nir/stage-aware-routing/data/main/scoring/gemma_d7_runs"
test ! -e "$H" || { echo "STOP: $H exists, use a new folder"; exit 1; }
test ! -e "$D" || { echo "STOP: $D exists, use a new folder"; exit 1; }
mkdir -p "$H"

loc2repair build-harness-predictions --runs-dir "$HOME/nir/stage-aware-routing/runs/main/qwen38/baseline_r2" \
  --out "$H/qwen38.predictions.jsonl" --model-name-or-path qwen3.8 </dev/null
loc2repair build-harness-predictions --runs-dir "$HOME/nir/stage-aware-routing/runs/main/gemma4/baseline_r2" \
  --out "$H/gemma4.predictions.jsonl" --model-name-or-path gemma-4-26B-A4B-it </dev/null

# The cleaned Gemma patch is scored on its own, from a one-task folder.
D="$D" python3 - <<'PY'
import json, os
from pathlib import Path
rows = [r for r in map(json.loads, open("data/main/scoring/gemma_d7.jsonl")) if r.get("d7_removed")]
assert len(rows) == 1
out = Path(os.environ["D"]) / rows[0]["instance_id"]
out.mkdir(parents=True)
with open(out / "result.json", "x") as f:
    json.dump(rows[0], f)
PY
loc2repair build-harness-predictions --runs-dir "$D" \
  --out "$H/gemma4_d7.predictions.jsonl" --model-name-or-path gemma-4-26B-A4B-it </dev/null

ids=$(python3 -c "import json; print(' '.join(t['instance_id'] for t in json.load(open('docs/main_tasks.json'))['tasks']))" </dev/null)
for id in $ids; do
    img="swebench/sweb.eval.x86_64.${id//__/_1776_}:latest"
    docker pull -q "$img" >/dev/null </dev/null
    docker image inspect "$img" >/dev/null </dev/null
done
echo "All 50 required Docker images verified."

cd "$H"
for r in main-qwen38 main-gemma4 main-gemma4-d7; do
    test ! -e "logs/run_evaluation/$r" || { echo "STOP: log folder for $r exists"; exit 1; }
    ! compgen -G "*.$r.json" >/dev/null || { echo "STOP: report file for $r exists"; exit 1; }
done
python -m swebench.harness.run_evaluation --dataset_name SWE-bench/SWE-bench_Verified --split test \
  --predictions_path qwen38.predictions.jsonl --max_workers 1 --cache_level env --clean false --run_id main-qwen38 </dev/null
python -m swebench.harness.run_evaluation --dataset_name SWE-bench/SWE-bench_Verified --split test \
  --predictions_path gemma4.predictions.jsonl --max_workers 1 --cache_level env --clean false --run_id main-gemma4 </dev/null
python -m swebench.harness.run_evaluation --dataset_name SWE-bench/SWE-bench_Verified --split test \
  --predictions_path gemma4_d7.predictions.jsonl --max_workers 1 --cache_level env --clean false --run_id main-gemma4-d7 </dev/null
BASH
```

The image IDs and digests used are in docs/images.tsv.

### 6h. Policy comparison

From the repository root. The package is not installed, so PYTHONPATH=src is needed.

```bash
PYTHONPATH=src python3 benchmarks/compare_policies.py --tasks docs/main_tasks.json \
  --qwen-run runs/main/qwen38/baseline_r2/baseline.jsonl --qwen-scores runs/main/harness/qwen3.8.main-qwen38.json \
  --gemma-run runs/main/gemma4/baseline_r2/baseline.jsonl --gemma-scores runs/main/harness/gemma-4-26B-A4B-it.main-gemma4.json \
  --reports data/main/explore/reports.jsonl --laya-report data/main/explore/laya_report.jsonl \
  --laya-issue data/main/explore/laya_issue.jsonl --out-md docs/main_results.md --out-json docs/main_results.json
```

### 6i. Supplementary analyses (post hoc)

```bash
PYTHONPATH=src python3 benchmarks/supplementary.py --results docs/main_results.json \
  --out-md docs/supplementary_results.md --out-json docs/supplementary_results.json
```

### 6j. Tests

```bash
python -m pytest -q
```

62 tests on synthetic data. No network or model calls.

### 6k. Figures and routing analyses (post hoc)

From the repository root every output goes to a new temporary folder and is compared with the committed file so nothing committed is overwritten. The block stops at the first file that differs. Please note that routing_analysis.py needs the two Laya decision files from 6e.

```bash
(
set -euo pipefail
T=$(mktemp -d)
PYTHONPATH=src python3 benchmarks/plot_results.py --results docs/main_results.json \
  --supplementary docs/supplementary_results.json --out-dir "$T/figures" </dev/null
python3 benchmarks/routing_analysis.py --results docs/main_results.json \
  --laya-report data/main/explore/laya_report.jsonl --laya-issue data/main/explore/laya_issue.jsonl \
  --out-md "$T/routing_analysis.md" --out-json "$T/routing_analysis.json" \
  --out-svg "$T/figures/thresholds.svg" </dev/null >/dev/null
python3 benchmarks/plot_decisions.py --analysis "$T/routing_analysis.json" \
  --out "$T/figures/decision_matrix.svg" </dev/null
python3 benchmarks/plot_simple_matrix.py --analysis "$T/routing_analysis.json" \
  --out "$T/figures/decision_matrix_simple.svg" </dev/null  
for f in comparison tradeoff matched_random ablation thresholds decision_matrix decision_matrix_simple; do
  cmp "$T/figures/$f.svg" "docs/figures/$f.svg"
done
cmp "$T/routing_analysis.md" docs/routing_analysis.md
cmp "$T/routing_analysis.json" docs/routing_analysis.json
echo "All figures and routing analysis files match."
)
```

### 6l. Published experimental inputs

The 7 input files are committed in runs/main/ and data/main/explore/. The block checks their hashes, rebuilds the main and supplementary results in a temporary folder and compares them with the committed files.

```bash
(
set -euo pipefail
sha256sum -c docs/data_sha256.txt
T=$(mktemp -d)
PYTHONPATH=src python3 benchmarks/compare_policies.py --tasks docs/main_tasks.json \
  --qwen-run runs/main/qwen38/baseline_r2/baseline.jsonl --qwen-scores runs/main/harness/qwen3.8.main-qwen38.json \
  --gemma-run runs/main/gemma4/baseline_r2/baseline.jsonl --gemma-scores runs/main/harness/gemma-4-26B-A4B-it.main-gemma4.json \
  --reports data/main/explore/reports.jsonl --laya-report data/main/explore/laya_report.jsonl \
  --laya-issue data/main/explore/laya_issue.jsonl --out-md "$T/main_results.md" --out-json "$T/main_results.json" </dev/null >/dev/null
cmp "$T/main_results.md" docs/main_results.md
cmp "$T/main_results.json" docs/main_results.json
PYTHONPATH=src python3 benchmarks/supplementary.py --results "$T/main_results.json" \
  --out-md "$T/supplementary.md" --out-json "$T/supplementary.json" </dev/null >/dev/null
cmp "$T/supplementary.md" docs/supplementary_results.md
cmp "$T/supplementary.json" docs/supplementary_results.json
echo "Main and supplementary results reproduced from the published inputs."
)
```

"""Run the full two-stage pipeline on one task (D13 live demonstration).

Steps: sanitized task file, gate (D11), Gemma exploration under the watchdog,
report extraction, Laya decision, gate for the chosen model, repair under the
watchdog. Every step is recorded in summary.json in the output folder.
The repair result is not scored here. Scoring uses the SWE-bench harness as before.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import uuid

from stage_routing import laya_client

# Laya answers with these names; the model server uses the full names.
MODEL_IDS = {"gemma-4": "gemma-4-26B-A4B-it", "qwen3.8": "qwen3.8"}
EXPLORE_MODEL = "gemma-4-26B-A4B-it"
EXPLORE_TIMEOUT, REPAIR_TIMEOUT = 600, 1800
# Sandbox settings required for every agent run (same as the main repair runs).
SANDBOX = {"LOC_REPAIR_SANDBOX_MODE": "docker", "LOC_REPAIR_SANDBOX_IMAGE": "loc2repair-sandbox:latest",
           "LOC_REPAIR_SANDBOX_NETWORK": "bridge"}

# Command the sandbox runs for exploration: write our config to /tmp, then start the agent with it.
EXPLORE_TEMPLATE = ('cd "{workspace}" && printf "%s" "$REPAIR_EXPLORE_CONFIG" > /tmp/explore.yaml && '
                    'OPENAI_BASE_URL="${{REPAIR_BASE_URL:-${{OPENAI_BASE_URL:-$LLM_BASE_URL}}}}" '
                    'OPENAI_API_KEY="${{REPAIR_API_KEY:-${{OPENAI_API_KEY:-$LLM_API_KEY}}}}" '
                    'mini --exit-immediately -y -c /tmp/explore.yaml -t {q_repair_prompt} -m "$REPAIR_MODEL"')


def run_cmd(cmd, env):
    """Run one command with no input, so it cannot read anything meant for the shell."""
    return subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL).returncode


def openai_probe(model, base_url, key, prompt):
    """Send one short prompt and return (seconds, reply text)."""
    from openai import OpenAI
    c = OpenAI(base_url=base_url, api_key=key, timeout=60)
    t = time.time()
    r = c.chat.completions.create(model=model, max_tokens=1024, messages=[{"role": "user", "content": prompt}])
    return time.time() - t, r.choices[0].message.content or ""


def gate(model, base_url, key, probe=openai_probe):
    """D11 gate: 3 unique prompts, each answered correctly within 10 s."""
    results = []
    for _ in range(3):
        tag = uuid.uuid4().hex[:8]
        try:
            secs, text = probe(model, base_url, key,
                               f"Code {tag}. Repeat the code, then write the number of letters in the word 'routing'.")
            results.append({"seconds": round(secs, 2), "valid": tag in text and "7" in text})
        except Exception as ex:
            results.append({"seconds": None, "valid": False, "error": type(ex).__name__})
    passed = all(r["valid"] and r["seconds"] is not None and r["seconds"] <= 10 for r in results)
    return {"model": model, "passed": passed, "probes": results}


def run_stage(out, name, task_file, list_file, dataset_root, timeout, env, run=run_cmd, template=None):
    """One agent run (exploration or repair) for one task, under the watchdog."""
    run_dir = os.path.join(out, name)
    cmd = [sys.executable, "scripts/supervise_run.py", "--out", os.path.join(run_dir, "baseline.jsonl"),
           "--tasks", list_file, "--",
           "loc2repair", "run-baseline", "--task-file", task_file, "--dataset-root", dataset_root,
           "--runs-dir", run_dir, "--out", os.path.join(run_dir, "baseline.jsonl"),
           "--workers", "1", "--timeout", str(timeout), "--resume"]
    if template:
        cmd += ["--repair-cmd-template", template]
    start = time.time()
    code = run(cmd, env)
    row = None
    path = os.path.join(run_dir, "baseline.jsonl")
    if os.path.exists(path):
        rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
        row = rows[0] if len(rows) == 1 else None
    usage = (row or {}).get("repair_usage") or {}
    return {"exit_code": code, "wall_sec": round(time.time() - start, 1), "status": (row or {}).get("status"),
            "elapsed_sec": (row or {}).get("elapsed_sec"), "agent_steps": usage.get("agent_steps"),
            "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
            "changed_files": (row or {}).get("changed_files")}


def main(argv=None, run=run_cmd, decide=None, probe=openai_probe):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-file", required=True, help="prepared task file containing the task")
    parser.add_argument("--instance-id", required=True)
    parser.add_argument("--dataset-root", required=True)
    parser.add_argument("--out-dir", required=True, help="new folder for this pipeline run")
    args = parser.parse_args(argv)
    decide = decide or laya_client.decide

    # Fresh folder only, absolute paths only (the agent runner works from its own folder).
    out = os.path.abspath(args.out_dir)
    if os.path.exists(out):
        sys.exit("STOP: output folder already exists")
    task_file, dataset_root = os.path.abspath(args.task_file), os.path.abspath(args.dataset_root)
    rows = [json.loads(l) for l in open(task_file, encoding="utf-8") if l.strip()]
    row = [r for r in rows if r.get("instance_id") == args.instance_id]
    if len(row) != 1:
        sys.exit(f"STOP: task {args.instance_id} found {len(row)} times in the task file")
    for k in ("REPAIR_BASE_URL", "REPAIR_API_KEY", "LAYA_URL", "LAYA_API_KEY"):
        if not os.environ.get(k):
            sys.exit(f"STOP: {k} is not set")
    # Agent commands must run inside the Docker sandbox, never directly on this machine.
    for k, v in SANDBOX.items():
        if os.environ.get(k) != v:
            sys.exit(f"STOP: {k} must be {v}")
    os.makedirs(out)

    summary = {"instance_id": args.instance_id, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    full, clean = os.path.join(out, "task_full.jsonl"), os.path.join(out, "task.jsonl")
    list_file = os.path.join(out, "task_list.json")
    open(full, "w", encoding="utf-8").write(json.dumps(row[0]) + "\n")
    json.dump({"tasks": [{"instance_id": args.instance_id}]}, open(list_file, "w"))

    def save():
        json.dump(summary, open(os.path.join(out, "summary.json"), "w"), indent=2)

    # 1. Sanitized copy of the task: no test names, no dataset hints.
    if run([sys.executable, "scripts/make_explore_tasks.py", "--tasks-in", full, "--tasks-out", clean], None) != 0:
        summary["stopped"] = "sanitizing failed"
        save()
        return 2

    base_env = dict(os.environ)
    for k in ("github_token", "LAYA_URL", "LAYA_API_KEY"):
        base_env.pop(k, None)

    # 2. Gate and exploration with Gemma.
    summary["explore_gate"] = gate(EXPLORE_MODEL, os.environ["REPAIR_BASE_URL"], os.environ["REPAIR_API_KEY"], probe)
    if not summary["explore_gate"]["passed"]:
        summary["stopped"] = "exploration gate failed"
        save()
        return 2
    env = dict(base_env, REPAIR_MODEL=EXPLORE_MODEL, REPAIR_EXPLORE_CONFIG=open("configs/explore.yaml").read())
    summary["exploration"] = run_stage(out, "explore", clean, list_file, dataset_root, EXPLORE_TIMEOUT,
                                       env, run, EXPLORE_TEMPLATE)
    # A watchdog stop means an infrastructure problem (D12): stop here instead of falling back.
    if summary["exploration"]["exit_code"] != 0:
        summary["stopped"] = "exploration run stopped by the watchdog"
        save()
        return 2

    # 3. Report extraction and checks.
    reports = os.path.join(out, "reports.jsonl")
    code = run([sys.executable, "scripts/extract_reports.py", "--run-dir", os.path.join(out, "explore"),
                "--tasks", clean, "--dataset-root", dataset_root, "--out", reports], None)
    report = json.loads(open(reports).readline()) if code == 0 and os.path.exists(reports) else None
    summary["report"] = report
    # A technical failure of the extraction stops the pipeline. An invalid report is handled below.
    if report is None or report.get("instance_id") != args.instance_id:
        summary["stopped"] = "report extraction failed or returned another task"
        save()
        return 2

    # 4. Laya decision. Without a valid report the task falls back to Qwen (D13).
    if report and report.get("valid"):
        summary["laya"] = decide(report["report"], os.environ["LAYA_URL"], os.environ["LAYA_API_KEY"])
        choice = summary["laya"]["choice"]
    else:
        summary["laya"] = None
        choice = laya_client.FALLBACK
        summary["fallback_reason"] = "no valid exploration report"
    model = MODEL_IDS[choice]
    summary["repair_model"] = model
    save()

    # 5. Gate and repair with the chosen model, same settings as the main repair runs.
    summary["repair_gate"] = gate(model, os.environ["REPAIR_BASE_URL"], os.environ["REPAIR_API_KEY"], probe)
    if not summary["repair_gate"]["passed"]:
        summary["stopped"] = "repair gate failed"
        save()
        return 2
    # The repair uses the original one-task file, the same input as the main repair runs.
    summary["repair"] = run_stage(out, "repair", full, list_file, dataset_root, REPAIR_TIMEOUT,
                                  dict(base_env, REPAIR_MODEL=model), run)
    summary["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if summary["repair"]["exit_code"] != 0:
        summary["stopped"] = "repair run stopped by the watchdog"
        save()
        return 2
    save()
    return 0


if __name__ == "__main__":
    sys.exit(main())

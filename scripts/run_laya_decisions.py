"""Ask Laya for a routing decision on every main task (D13).

Two sets of decisions, each written to its own file, one line per task:
- with report: the exploration report, only for tasks with a valid report
  (tasks without one are skipped on purpose and fall back to Qwen later);
- issue only (ablation): the issue text of every task.
Each line holds the task ID and the full decision record from laya_client,
with every attempt. Lines are written as they come, so a stopped run keeps its results.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from stage_routing import laya_client  # noqa: E402


def load_jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def main(argv=None, decide=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--task-list", required=True, help="docs/main_tasks.json")
    ap.add_argument("--tasks", required=True, help="sanitized task file used for exploration (issue texts)")
    ap.add_argument("--reports", required=True, help="reports.jsonl from extract_reports.py")
    ap.add_argument("--out-report", required=True)
    ap.add_argument("--out-issue", required=True)
    a = ap.parse_args(argv)
    decide = decide or laya_client.decide

    # New output files only.
    for out in (a.out_report, a.out_issue):
        if os.path.exists(out):
            sys.exit(f"STOP: {out} already exists")
    url, key = os.environ.get("LAYA_URL"), os.environ.get("LAYA_API_KEY")
    if not url or not key:
        sys.exit("STOP: LAYA_URL or LAYA_API_KEY is not set")

    # Inputs must cover exactly the frozen task list, without duplicates.
    ids = [t["instance_id"] for t in json.load(open(a.task_list))["tasks"]]
    tasks, reports = load_jsonl(a.tasks), load_jsonl(a.reports)
    for name, rows in (("tasks", tasks), ("reports", reports)):
        got = [r["instance_id"] for r in rows]
        if len(got) != len(set(got)) or sorted(got) != sorted(ids):
            sys.exit(f"STOP: {name} does not match the task list exactly")
    issue = {r["instance_id"]: r.get("issue_text") or "" for r in tasks}
    report = {r["instance_id"]: r for r in reports}
    if any(not issue[t].strip() for t in ids):
        sys.exit("STOP: a task has an empty issue text")

    counts = {"report": [0, 0, 0], "issue": [0, 0, 0]}   # decisions, fallbacks, shortened
    start = time.time()
    # "x" creates a new file and fails if it already exists, so earlier results can never be overwritten.
    with open(a.out_report, "x", encoding="utf-8") as fr, open(a.out_issue, "x", encoding="utf-8") as fi:
        for t in ids:
            # With report: only valid reports are sent. The others are skipped on purpose (D13).
            if report[t].get("valid") is True:
                d = decide(report[t]["report"], url, key)
                fr.write(json.dumps(dict(d, instance_id=t)) + "\n"); fr.flush()
                c = counts["report"]; c[0] += 1; c[1] += d["fallback"]; c[2] += any(x.get("shortened") for x in d["attempts"])
            # Issue only (ablation): every task.
            d = decide(issue[t], url, key)
            fi.write(json.dumps(dict(d, instance_id=t)) + "\n"); fi.flush()
            c = counts["issue"]; c[0] += 1; c[1] += d["fallback"]; c[2] += any(x.get("shortened") for x in d["attempts"])
    skipped = sum(1 for t in ids if report[t].get("valid") is not True)
    print(f"with report: {counts['report'][0]} decisions, {skipped} skipped (no valid report), "
          f"{counts['report'][1]} fallbacks, {counts['report'][2]} shortened")
    print(f"issue only:  {counts['issue'][0]} decisions, {counts['issue'][1]} fallbacks, {counts['issue'][2]} shortened")
    print(f"time: {time.time() - start:.1f} s")


if __name__ == "__main__":
    main()

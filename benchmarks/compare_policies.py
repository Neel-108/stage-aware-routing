"""Build the policy comparison table for the main experiment (D13).

Run from the repository root, after scoring:
  PYTHONPATH=src python3 benchmarks/compare_policies.py --tasks docs/main_tasks.json \
    --qwen-run RUN.jsonl --qwen-scores REPORT.json --gemma-run RUN.jsonl --gemma-scores REPORT.json \
    --reports reports.jsonl --laya-report laya_report.jsonl --laya-issue laya_issue.jsonl \
    --out-md docs/main_results.md --out-json docs/main_results.json
"""
import argparse
import json
import os
import sys

from stage_routing import compare as C
from stage_routing import policies as P


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ("tasks", "qwen-run", "qwen-scores", "gemma-run", "gemma-scores", "reports", "laya-report",
              "laya-issue", "out-md", "out-json"):
        ap.add_argument(f"--{k}", required=True)
    ap.add_argument("--exclude", help="file with one task ID per line: confirmed infrastructure failures (D12)")
    a = ap.parse_args(argv)
    for out in (a.out_md, a.out_json):
        if os.path.exists(out):
            sys.exit(f"STOP: {out} already exists")

    ids = [t["instance_id"] for t in json.load(open(a.tasks))["tasks"]]
    excluded = [l.strip() for l in open(a.exclude) if l.strip()] if a.exclude else []
    if not set(excluded) <= set(ids):
        sys.exit("STOP: excluded IDs are not all in the task list")
    kept = [t for t in ids if t not in set(excluded)]

    # Repair records for both models. Every task must have exactly one run row and consistent scores.
    repairs = {}
    for model, run, scores in ((P.QWEN, a.qwen_run, a.qwen_scores), (P.GEMMA, a.gemma_run, a.gemma_scores)):
        rows = C.by_id(C.load_jsonl(run), run)
        if set(rows) != set(ids):
            sys.exit(f"STOP: {run} does not cover exactly the task list")
        rep = json.load(open(scores))
        res, unres = set(rep.get("resolved_ids") or []), set(rep.get("unresolved_ids") or [])
        if res & unres:
            sys.exit(f"STOP: {scores} lists tasks as both resolved and unresolved")
        if not (res | unres) <= set(ids):
            sys.exit(f"STOP: {scores} has tasks outside the task list")
        # Excluded tasks are skipped before their scores are checked.
        try:
            repairs[model] = {t: C.repair_record(rows[t], res, unres) for t in kept}
        except ValueError as ex:
            sys.exit(f"STOP: {ex}")

    reports = C.by_id(C.load_jsonl(a.reports), a.reports)
    laya_rep = C.by_id(C.load_jsonl(a.laya_report), a.laya_report)
    laya_issue = C.by_id(C.load_jsonl(a.laya_issue), a.laya_issue)
    for name, d in (("reports", reports), ("laya-report", laya_rep), ("laya-issue", laya_issue)):
        if not set(d) <= set(ids):
            sys.exit(f"STOP: {name} has tasks outside the task list")

    used, results = C.evaluate(ids, repairs, reports, laya_rep, laya_issue, excluded)
    lines = C.summarize(used, results)
    open(a.out_md, "w").write(C.markdown(lines, excluded))
    json.dump({"tasks": used, "excluded": excluded, "summary": lines,
               "per_task": {k: v["rows"] for k, v in results.items()},
               "fallbacks": {k: v["fallbacks"] for k, v in results.items() if v["fallbacks"]}},
              open(a.out_json, "w"), indent=2)
    print(open(a.out_md).read())


if __name__ == "__main__":
    main()

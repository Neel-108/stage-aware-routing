"""Compare routing policies on the main tasks (D13).

Repair outcomes come from the completed repair runs and their harness scores.
Overhead comes from the exploration reports and the Laya decisions.
Each policy pays only for the steps it uses. Missing usage stays missing:
a task with a missing value is left out of that total and counted as missing.
Statistics: exact McNemar test for resolved tasks, paired bootstrap for tokens and time.
"""
import json
import math
import random

from stage_routing import policies as P

# Seed for the bootstrap (D13).
BOOT_SEED, BOOT_N = 2029, 10_000


def load_jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def by_id(rows, what):
    """Index rows by task ID. Duplicate IDs are an error."""
    out = {}
    for r in rows:
        if r["instance_id"] in out:
            raise ValueError(f"duplicate task {r['instance_id']} in {what}")
        out[r["instance_id"]] = r
    return out


def add(*values):
    """Sum of values, or None if any value is missing."""
    return None if any(v is None for v in values) else sum(values)


def repair_record(row, resolved_ids, unresolved_ids):
    """Outcome, tokens and time of one repair run.
    Finished runs need a score. Timeouts are not scored and count as unresolved (D8).
    Finished runs with an empty patch are not sent to the harness and also count as unresolved (D8).
    A missing predicted_diff field is not treated as an empty patch.
    Any other status is unclassified and must be handled as an infrastructure case (D12)."""
    u = row.get("repair_usage") or {}
    status = row.get("status")
    if status == "ok":
        empty = "predicted_diff" in row and not (
            isinstance(row["predicted_diff"], str) and row["predicted_diff"].strip())
        if row["instance_id"] in resolved_ids:
            if empty:
                raise ValueError(f"{row['instance_id']} has an empty patch but is scored as resolved")
            solved = True
        elif row["instance_id"] in unresolved_ids:
            solved = False
        elif empty:
            solved = False
        else:
            raise ValueError(f"{row['instance_id']} finished but has no score")
    elif status == "timeout":
        solved = False
    else:
        raise ValueError(f"{row['instance_id']} has unclassified status {status!r}")
    return {"solved": solved, "tokens": add(u.get("input_tokens"), u.get("output_tokens")),
            "sec": row.get("elapsed_sec")}


def explore_overhead(report):
    if report is None:
        return {"tokens": None, "sec": None}
    return {"tokens": add(report.get("input_tokens"), report.get("output_tokens")), "sec": report.get("elapsed_sec")}


def laya_overhead(decision, skipped=False):
    """Tokens and time of all Laya attempts for one task, failed ones included.
    skipped=True means Laya was not called on purpose (no valid report), so the cost is zero."""
    if decision is None:
        return {"tokens": 0, "sec": 0} if skipped else {"tokens": None, "sec": None}
    att = decision.get("attempts") or []
    toks = [add(a.get("input_tokens"), a.get("output_tokens")) for a in att]
    secs = [a.get("latency_sec") for a in att]
    return {"tokens": add(*toks) if att else None, "sec": add(*secs) if att else None}


def mcnemar(a, b):
    """Exact two-sided McNemar test. a, b: dicts task -> solved. Returns (only_a, only_b, p)."""
    only_a = sum(1 for t in a if a[t] and not b[t])
    only_b = sum(1 for t in a if b[t] and not a[t])
    n = only_a + only_b
    if n == 0:
        return only_a, only_b, 1.0
    k = min(only_a, only_b)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return only_a, only_b, min(1.0, p)


def bootstrap_diff(x, y, seed=BOOT_SEED, n=BOOT_N):
    """Paired bootstrap of sum(x) - sum(y) over tasks with both values. Returns (diff, low, high, tasks)."""
    pairs = [(x[t], y[t]) for t in x if x[t] is not None and y[t] is not None]
    if not pairs:
        return None, None, None, 0
    d = [a - b for a, b in pairs]
    rng = random.Random(seed)
    sums = sorted(sum(rng.choice(d) for _ in d) for _ in range(n))
    return sum(d), sums[int(0.025 * n)], sums[int(0.975 * n) - 1], len(d)


def evaluate(all_ids, repairs, reports, laya_rep, laya_issue, excluded=()):
    """Per-task results of every policy on the common evaluable task set.
    Assignments are made on the full frozen task list, so exclusions do not change them.
    repairs: {"qwen3.8": {task: record}, "gemma-4": {task: record}} for the kept tasks."""
    all_ids = P.check_ids(all_ids)
    ids = [t for t in all_ids if t not in set(excluded)]
    report_fb = P.report_fallbacks(all_ids, reports)
    laya_a = P.laya(all_ids, laya_rep)
    assign = {
        "Always Qwen": (P.always(all_ids, P.QWEN), set()),
        "Always Gemma": (P.always(all_ids, P.GEMMA), set()),
        "Random (p = 0.5)": (P.random_half(all_ids), set()),
        "Matched random": (P.matched_random(all_ids, P.gemma_count(laya_a)), set()),
        "One-file rule": (P.one_file_rule(all_ids, reports), {"explore"}),
        "Laya with report": (laya_a, {"explore", "laya_rep"}),
        "Laya, issue only (ablation)": (P.laya(all_ids, laya_issue), {"laya_issue"}),
    }
    # Laya is not called when the report is invalid; record that reason instead of "no Laya decision".
    laya_rep_fb = P.laya_fallbacks(all_ids, laya_rep)
    for t, why in report_fb.items():
        if t not in laya_rep:
            laya_rep_fb[t] = f"Laya skipped, {why}"
    fallbacks = {"One-file rule": report_fb, "Laya with report": laya_rep_fb,
                 "Laya, issue only (ablation)": P.laya_fallbacks(all_ids, laya_issue)}
    over = {"explore": {t: explore_overhead(reports.get(t)) for t in ids},
            "laya_rep": {t: laya_overhead(laya_rep.get(t), skipped=t in report_fb) for t in ids},
            "laya_issue": {t: laya_overhead(laya_issue.get(t)) for t in ids}}
    out = {}
    for name, (a, parts) in assign.items():
        rows = {}
        for t in ids:
            r = repairs[a[t]][t]
            ot = add(*[over[p][t]["tokens"] for p in parts]) if parts else 0
            osec = add(*[over[p][t]["sec"] for p in parts]) if parts else 0
            rows[t] = {"model": a[t], "solved": r["solved"], "repair_tokens": r["tokens"], "repair_sec": r["sec"],
                       "overhead_tokens": ot, "overhead_sec": osec,
                       "tokens": add(r["tokens"], ot), "sec": add(r["sec"], osec)}
        out[name] = {"rows": rows, "fallbacks": {t: v for t, v in fallbacks.get(name, {}).items() if t in ids}}
    out.update(oracles(ids, repairs))
    return ids, out


def oracles(ids, repairs):
    """Bounds from known outcomes. Among models that solve, pick the cheapest; if neither solves,
    count the cheaper run (same rule as the pilot). Overhead is not included.
    If a needed cost is missing, the cheapest choice is not certain and the row is marked uncertain."""
    res = {}
    for name, key in (("Token-oracle (bound)", "tokens"), ("Time-oracle (bound)", "sec")):
        rows = {}
        for t in ids:
            q, g = repairs[P.QWEN][t], repairs[P.GEMMA][t]
            cands = [(m, r) for m, r in ((P.QWEN, q), (P.GEMMA, g)) if r["solved"]] or [(P.QWEN, q), (P.GEMMA, g)]
            uncertain = len(cands) > 1 and any(r[key] is None for _, r in cands)
            known = [c for c in cands if c[1][key] is not None] or cands
            m, r = min(known, key=lambda c: c[1][key] if c[1][key] is not None else math.inf)
            rows[t] = {"model": m, "solved": r["solved"], "repair_tokens": r["tokens"], "repair_sec": r["sec"],
                       "overhead_tokens": 0, "overhead_sec": 0, "tokens": r["tokens"], "sec": r["sec"],
                       "bound_uncertain": uncertain}
        res[name] = {"rows": rows, "fallbacks": {}}
    return res


def summarize(ids, results):
    """One summary line per policy, plus tests against always-Qwen and always-Gemma."""
    lines = []
    for name, res in results.items():
        rows = res["rows"]

        def total(k):
            vals = [rows[t][k] for t in ids]
            present = [v for v in vals if v is not None]
            return (sum(present) if present else None), len(vals) - len(present)

        tok, tok_miss = total("tokens")
        sec, sec_miss = total("sec")
        ov_tok, ov_tok_miss = total("overhead_tokens")
        ov_sec, ov_sec_miss = total("overhead_sec")
        r6 = lambda v, d, k: None if v is None else round(v / d, k)
        line = {"policy": name, "resolved": sum(rows[t]["solved"] for t in ids), "tasks": len(ids),
                "to_gemma": sum(rows[t]["model"] == P.GEMMA for t in ids), "fallbacks": len(res["fallbacks"]),
                "tokens_M": r6(tok, 1e6, 2), "tokens_missing": tok_miss,
                "overhead_tokens_M": r6(ov_tok, 1e6, 3), "overhead_tokens_missing": ov_tok_miss,
                "hours": r6(sec, 3600, 2), "time_missing": sec_miss,
                "overhead_hours": r6(ov_sec, 3600, 3), "overhead_time_missing": ov_sec_miss,
                "bound_uncertain": sum(1 for t in ids if rows[t].get("bound_uncertain"))}
        for ref in ("Always Qwen", "Always Gemma"):
            if name == ref:
                continue
            a = {t: rows[t]["solved"] for t in ids}
            b = {t: results[ref]["rows"][t]["solved"] for t in ids}
            oa, ob, p = mcnemar(a, b)
            dt = bootstrap_diff({t: rows[t]["tokens"] for t in ids}, {t: results[ref]["rows"][t]["tokens"] for t in ids})
            ds = bootstrap_diff({t: rows[t]["sec"] for t in ids}, {t: results[ref]["rows"][t]["sec"] for t in ids})
            line[f"vs {ref}"] = {"only_policy": oa, "only_ref": ob, "mcnemar_p": round(p, 4),
                                 "tokens_diff_M": None if dt[0] is None else [round(v / 1e6, 2) for v in dt[:3]],
                                 "tokens_paired_tasks": dt[3],
                                 "hours_diff": None if ds[0] is None else [round(v / 3600, 2) for v in ds[:3]],
                                 "time_paired_tasks": ds[3]}
        lines.append(line)
    return lines


def markdown(lines, excluded):
    """Results as Markdown tables. 'n/a' means no value was available at all."""
    def cell(v, miss):
        if v is None:
            return "n/a"
        return f"{v} ({miss} missing)" if miss else f"{v}"
    out = ["| Policy | Resolved | To Gemma | Fallbacks | Tokens (M) | Overhead tokens (M) | Time (h) | Overhead time (h) |",
           "|---|---|---|---|---|---|---|---|"]
    for l in lines:
        name = l["policy"] + (f" ({l['bound_uncertain']} uncertain)" if l["bound_uncertain"] else "")
        out.append(f"| {name} | {l['resolved']}/{l['tasks']} | {l['to_gemma']} | {l['fallbacks']} | "
                   f"{cell(l['tokens_M'], l['tokens_missing'])} | {cell(l['overhead_tokens_M'], l['overhead_tokens_missing'])} | "
                   f"{cell(l['hours'], l['time_missing'])} | {cell(l['overhead_hours'], l['overhead_time_missing'])} |")
    out += ["", "| Policy | vs | Only policy solves | Only reference solves | McNemar p | Tokens diff (M) [95% CI] | Paired tasks | Time diff (h) [95% CI] | Paired tasks |",
            "|---|---|---|---|---|---|---|---|---|"]
    for l in lines:
        for ref in ("Always Qwen", "Always Gemma"):
            s = l.get(f"vs {ref}")
            if not s:
                continue
            tk = "n/a" if s["tokens_diff_M"] is None else f"{s['tokens_diff_M'][0]} [{s['tokens_diff_M'][1]}, {s['tokens_diff_M'][2]}]"
            hr = "n/a" if s["hours_diff"] is None else f"{s['hours_diff'][0]} [{s['hours_diff'][1]}, {s['hours_diff'][2]}]"
            out.append(f"| {l['policy']} | {ref} | {s['only_policy']} | {s['only_ref']} | {s['mcnemar_p']} | "
                       f"{tk} | {s['tokens_paired_tasks']} | {hr} | {s['time_paired_tasks']} |")
    out += ["", f"Tasks excluded as confirmed infrastructure failures (D12): {len(excluded)}.",
            "Oracles use known outcomes and include no overhead. They are bounds. 'Uncertain' marks tasks where a missing cost leaves the cheapest choice open.",
            f"Bootstrap: {BOOT_N} paired resamples, seed {BOOT_SEED}. A non-significant difference does not show equivalence."]
    return "\n".join(out) + "\n"

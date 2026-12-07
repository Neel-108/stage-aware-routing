"""Supplementary analyses for the main experiment (post hoc).

These were proposed after the main results were seen, so they are reported as
supplementary. They do not change D13 or docs/main_results.md, and they only read
the committed results file.

1. Direct paired comparisons of Laya with report against matched random, Laya with
   issue only and the one-file rule, using the same McNemar test and bootstrap as the main table.
2. Matched random repeated 10,000 times. Each draw sends exactly as many tasks to Gemma
   as Laya with report did and the rest to Qwen, with no overhead. This shows where Laya
   falls among random choices with the same model mix. The shares are Monte Carlo tail
   probabilities, conditional on the observed repair outcomes (one run per model).
"""
import argparse
import json
import os
import random

from stage_routing import compare as C

SIM_SEED = 2030
SIM_N = 10000
LAYA = "Laya with report"
REFS = ("Matched random", "Laya, issue only (ablation)", "One-file rule")
QWEN, GEMMA = "Always Qwen", "Always Gemma"


def paired(rows, ids, policy, ref):
    """Same paired statistics as the main table, for one pair of policies."""
    a = {t: rows[policy][t]["solved"] for t in ids}
    b = {t: rows[ref][t]["solved"] for t in ids}
    oa, ob, p = C.mcnemar(a, b)
    dt = C.bootstrap_diff({t: rows[policy][t]["tokens"] for t in ids}, {t: rows[ref][t]["tokens"] for t in ids})
    ds = C.bootstrap_diff({t: rows[policy][t]["sec"] for t in ids}, {t: rows[ref][t]["sec"] for t in ids})
    return {"policy": policy, "vs": ref, "only_policy": oa, "only_ref": ob, "mcnemar_p": round(p, 4),
            "tokens_diff_M": None if dt[0] is None else [round(v / 1e6, 2) for v in dt[:3]],
            "tokens_paired_tasks": dt[3],
            "hours_diff": None if ds[0] is None else [round(v / 3600, 2) for v in ds[:3]],
            "time_paired_tasks": ds[3]}


def simulate(qwen, gemma, ids, k, seed=SIM_SEED, n=SIM_N):
    """Repeat matched random n times with exactly k tasks sent to Gemma.
    qwen, gemma: dicts task -> row. Returns lists of resolved count, tokens and seconds per draw."""
    for t in ids:
        for row in (qwen[t], gemma[t]):
            if row["tokens"] is None or row["sec"] is None:
                raise ValueError(f"{t}: missing tokens or time")
    rng = random.Random(seed)
    res, tok, sec = [], [], []
    for _ in range(n):
        g = set(rng.sample(ids, k))
        pick = [gemma[t] if t in g else qwen[t] for t in ids]
        res.append(sum(1 for r in pick if r["solved"]))
        tok.append(sum(r["tokens"] for r in pick))
        sec.append(sum(r["sec"] for r in pick))
    return res, tok, sec


def share(values, laya, better):
    """Monte Carlo tail probability: share of draws at least as good as Laya, with the +1 correction.
    better: "higher" for resolved, "lower" for tokens and time."""
    hits = sum(1 for v in values if (v >= laya if better == "higher" else v <= laya))
    return (hits + 1) / (len(values) + 1)


def joint_share(res, tok, laya_res, laya_tok):
    """Share of draws that solve at least as many tasks as Laya while using fewer tokens, with the +1 correction."""
    hits = sum(1 for r, t in zip(res, tok) if r >= laya_res and t < laya_tok)
    return (hits + 1) / (len(res) + 1)


def spread(values):
    v = sorted(values)
    n = len(v)
    return {"mean": sum(v) / n, "low": v[int(0.025 * n)], "high": v[int(0.975 * n) - 1]}


def run(results):
    rows = results["per_task"]
    ids = sorted(rows[QWEN])
    assert len(ids) == 50, len(ids)
    for name in (LAYA, QWEN, GEMMA) + REFS:
        assert sorted(rows[name]) == ids, name
    gemma_model = rows[GEMMA][ids[0]]["model"]
    k = sum(1 for t in ids if rows[LAYA][t]["model"] == gemma_model)
    k_matched = sum(1 for t in ids if rows["Matched random"][t]["model"] == gemma_model)
    assert k == k_matched, (k, k_matched)

    pairs = [paired(rows, ids, LAYA, ref) for ref in REFS]
    res, tok, sec = simulate(rows[QWEN], rows[GEMMA], ids, k)
    laya_res = sum(1 for t in ids if rows[LAYA][t]["solved"])
    laya_tok = sum(rows[LAYA][t]["tokens"] for t in ids)
    laya_sec = sum(rows[LAYA][t]["sec"] for t in ids)
    sim = {"seed": SIM_SEED, "draws": SIM_N, "tasks_to_gemma": k,
           "resolved": {"laya": laya_res, **spread(res), "tail_probability": share(res, laya_res, "higher")},
           "tokens_M": {"laya": laya_tok / 1e6, **{x: y / 1e6 for x, y in spread(tok).items()},
                        "tail_probability": share(tok, laya_tok, "lower")},
           "hours": {"laya": laya_sec / 3600, **{x: y / 3600 for x, y in spread(sec).items()},
                     "tail_probability": share(sec, laya_sec, "lower")},
           "at_least_as_many_resolved_and_fewer_tokens": joint_share(res, tok, laya_res, laya_tok)}
    return {"paired": pairs, "matched_random_simulation": sim}


def markdown(out):
    s = out["matched_random_simulation"]
    lines = ["# Supplementary analyses (post hoc)", "",
             "Proposed after the main results were seen. They do not change D13 or docs/main_results.md.", "",
             "## Direct paired comparisons", "",
             "| Policy | vs | Only policy solves | Only reference solves | McNemar p | Tokens diff (M) [95% CI] | Paired tasks | Time diff (h) [95% CI] | Paired tasks |",
             "|---|---|---|---|---|---|---|---|---|"]
    for p in out["paired"]:
        td = "n/a" if p["tokens_diff_M"] is None else f"{p['tokens_diff_M'][0]} [{p['tokens_diff_M'][1]}, {p['tokens_diff_M'][2]}]"
        hd = "n/a" if p["hours_diff"] is None else f"{p['hours_diff'][0]} [{p['hours_diff'][1]}, {p['hours_diff'][2]}]"
        lines.append(f"| {p['policy']} | {p['vs']} | {p['only_policy']} | {p['only_ref']} | {p['mcnemar_p']} | "
                     f"{td} | {p['tokens_paired_tasks']} | {hd} | {p['time_paired_tasks']} |")
    lines += ["", f"## Matched random repeated {s['draws']} times (seed {s['seed']}, {s['tasks_to_gemma']} tasks to Gemma per draw)", "",
              "| Metric | Laya with report | Random draws mean | 95% range of draws | Monte Carlo tail probability |",
              "|---|---|---|---|---|"]
    for key, label, fmt in (("resolved", "Resolved", "{:.1f}"), ("tokens_M", "Tokens (M)", "{:.2f}"), ("hours", "Time (h)", "{:.2f}")):
        m = s[key]
        lines.append(f"| {label} | {fmt.format(m['laya'])} | {fmt.format(m['mean'])} | "
                     f"{fmt.format(m['low'])} to {fmt.format(m['high'])} | {m['tail_probability']:.4f} |")
    lines += ["", f"Share of draws that solve at least as many tasks as Laya while using fewer tokens: "
                  f"{s['at_least_as_many_resolved_and_fewer_tokens']:.4f}", "",
              "Tail probability: share of random draws at least as good as Laya on that metric, (hits + 1) / (draws + 1).",
              "It is conditional on the observed repair outcomes: one run per model, so run to run variation is not measured.",
              "Laya totals include exploration and Laya overhead. Random draws have no overhead."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", required=True)
    ap.add_argument("--out-md", required=True)
    ap.add_argument("--out-json", required=True)
    a = ap.parse_args(argv)
    for path in (a.out_md, a.out_json):
        if os.path.exists(path):
            raise SystemExit(f"STOP: {path} already exists")
    out = run(json.load(open(a.results)))
    with open(a.out_json, "x") as f:
        json.dump(out, f, indent=2)
    with open(a.out_md, "x") as f:
        f.write(markdown(out))
    print(markdown(out))

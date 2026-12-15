"""Routing analyses requested by the advisor on 15 Dec (supplementary, post hoc).

1. Routing decisions: each Laya decision against the known outcomes of both models.
2. Laya's probabilities and confidence: values, and results by confidence band.
3. Threshold curve: send a task to Gemma only if Laya's Gemma probability is at least t.

Only existing results are used: docs/main_results.json and the two Laya decision files.
No model is called. D13 and the main results stay unchanged.
The probabilities are used as Laya gave them. They are not assumed to be calibrated.
No threshold is recommended, because every threshold is measured on the same 50 tasks.

Run from the repository root:
python3 benchmarks/routing_analysis.py --results docs/main_results.json \
  --laya-report data/main/explore/laya_report.jsonl --laya-issue data/main/explore/laya_issue.jsonl \
  --out-md docs/routing_analysis.md --out-json docs/routing_analysis.json --out-svg docs/figures/thresholds.svg
"""
import argparse
import json
import math
import os
import sys
from statistics import median

QWEN, GEMMA = "qwen3.8", "gemma-4"
LAYA, ISSUE = "Laya with report", "Laya, issue only (ablation)"
BANDS = [(0.50, 0.55), (0.55, 0.60), (0.60, 0.65), (0.65, 1.01)]
THRESHOLDS = [round(0.30 + 0.01 * i, 2) for i in range(46)]  # 0.30 to 0.75


def fail(msg):
    sys.exit(f"STOP: {msg}")


def load_decisions(path, results_rows):
    """Laya records with the attempt behind the final choice. Values must be numbers between 0 and 1."""
    out = {}
    for line in open(path):
        if not line.strip():
            continue
        r = json.loads(line)
        t = r["instance_id"]
        if t in out:
            fail(f"duplicate task {t} in {path}")
        if r.get("fallback"):
            out[t] = {"fallback": True, "choice": QWEN, "reason": r.get("failure")}
            continue
        ok = [a for a in r["attempts"] if not a.get("error") and isinstance(a.get("probabilities"), dict)]
        if not ok:
            fail(f"{t}: no accepted attempt")
        a = ok[-1]
        if a.get("choice") != r["choice"]:
            fail(f"{t}: final attempt does not match the recorded choice")
        p = a["probabilities"]
        vals = [p.get(GEMMA), p.get(QWEN), a.get("confidence"), a.get("answer_confidence")]
        if any(not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1 for v in vals):
            fail(f"{t}: probability or confidence missing or outside 0 to 1")
        if abs(p[GEMMA] + p[QWEN] - 1) > 0.01:
            fail(f"{t}: probabilities do not sum to 1")
        out[t] = {"fallback": False, "choice": r["choice"], "p_gemma": p[GEMMA],
                  "confidence": a["confidence"], "answer_confidence": a["answer_confidence"]}
    # The choices must be the ones used in the committed results.
    for t, d in out.items():
        if results_rows[t]["model"] != d["choice"]:
            fail(f"{t}: choice differs from docs/main_results.json")
    return out


def outcome(q, g, t):
    return ("both" if q[t]["solved"] and g[t]["solved"] else "qwen only" if q[t]["solved"]
            else "gemma only" if g[t]["solved"] else "neither")


CATEGORY = {
    (GEMMA, "both"): "Gemma chosen, both models solve",
    (GEMMA, "gemma only"): "Gemma chosen, only Gemma solves: right",
    (GEMMA, "qwen only"): "Gemma chosen, only Qwen solves: routing error, task lost",
    (GEMMA, "neither"): "Gemma chosen, neither solves: no loss",
    (QWEN, "both"): "Qwen chosen, both models solve",
    (QWEN, "qwen only"): "Qwen chosen, only Qwen solves: right",
    (QWEN, "gemma only"): "Qwen chosen, only Gemma solves: routing error, task lost",
    (QWEN, "neither"): "Qwen chosen, neither solves: no loss",
}
LOST = {(GEMMA, "qwen only"), (QWEN, "gemma only")}


def decision_table(dec, q, g):
    """Counts per category, fallbacks by outcome, and for tasks both models solved:
    how often Gemma's repair used fewer tokens than Qwen's."""
    counts = {k: 0 for k in CATEGORY}
    both_gemma_fewer = {GEMMA: 0, QWEN: 0}
    fallbacks = {"both": 0, "qwen only": 0, "gemma only": 0, "neither": 0}
    for t, d in dec.items():
        o = outcome(q, g, t)
        if d["fallback"]:
            fallbacks[o] += 1
        else:
            counts[(d["choice"], o)] += 1
            if o == "both" and g[t]["tokens"] < q[t]["tokens"]:
                both_gemma_fewer[d["choice"]] += 1
    return counts, fallbacks, both_gemma_fewer


def bands(dec, q, g):
    rows = []
    for lo, hi in BANDS:
        ts = [t for t, d in dec.items() if not d["fallback"] and lo <= d["answer_confidence"] < hi]
        lost = sum(1 for t in ts if (dec[t]["choice"], outcome(q, g, t)) in LOST)
        solved = sum(1 for t in ts if (q if dec[t]["choice"] == QWEN else g)[t]["solved"])
        rows.append({"band": f"{lo:.2f} to {min(hi, 1):.2f}", "tasks": len(ts), "routing_errors": lost,
                     "resolved": solved, "resolved_rate": round(solved / len(ts), 3) if ts else None})
    return rows


def threshold_curve(rep, pt):
    """Gemma if P(gemma) >= t for valid reports. Fallbacks stay Qwen. Overhead per task as in the main table."""
    q, g, laya = pt["Always Qwen"], pt["Always Gemma"], pt[LAYA]
    ids = sorted(laya)
    rows = []
    for t in [0.0] + THRESHOLDS + [1.01]:
        res = tok = sec = n_g = 0
        for i in ids:
            d = rep.get(i)
            to_gemma = d is not None and not d["fallback"] and d["p_gemma"] >= t
            r = g[i] if to_gemma else q[i]
            n_g += to_gemma
            res += r["solved"]
            tok += r["tokens"] + laya[i]["overhead_tokens"]
            sec += r["sec"] + laya[i]["overhead_sec"]
        rows.append({"threshold": t, "to_gemma": n_g, "resolved": res, "tokens_M": round(tok / 1e6, 2),
                     "hours": round(sec / 3600, 2)})
    return rows


def curve_svg(curve, original, marked, always_qwen):
    """Two panels: resolved tasks against tokens and against time, one point per threshold,
    joined in threshold order. Laya's own choice (t = 0.50) in blue, t = 0.64 marked, always Qwen as an open square."""
    font = 'font-family="Helvetica, Arial, sans-serif"'
    def text(x, y, s, size=12, color="#191919", anchor="start", weight="normal"):
        return f'<text x="{x:.1f}" y="{y:.1f}" {font} font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>'
    W, H = 1040, 540
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         "<title>Resolved tasks against tokens and time for different Laya thresholds</title>",
         f'<rect width="{W}" height="{H}" fill="white"/>',
         text(30, 32, "Accuracy and cost across routing thresholds (post hoc)", 16, weight="bold"),
         text(30, 55, "Gemma if Laya's Gemma probability is at least t, otherwise Qwen. Invalid reports always go to Qwen. Overhead included.", 12, "#666666"),
         text(30, 73, "All thresholds are measured on the same 50 tasks. t = 0.64 was marked after seeing the results and is not a recommendation.", 12, "#666666"),
         text(30, 112, "Resolved tasks (of 50)", 12, "#666666")]
    ordered = sorted(curve, key=lambda c: c["threshold"])
    for key, label, x0, xmin, xmax, step, unit in (("tokens_M", "Tokens (millions)", 80, 40, 120, 10, "M"),
                                                   ("hours", "Time (hours)", 580, 4, 12, 1, " h")):
        y0, w, h, ymin, ymax = 130, 420, 300, 15, 45
        def px(v): return x0 + (v - xmin) / (xmax - xmin) * w
        def py(v): return y0 + h - (v - ymin) / (ymax - ymin) * h
        for v in range(ymin, ymax + 1, 5):
            p.append(f'<line x1="{x0}" y1="{py(v):.1f}" x2="{x0 + w}" y2="{py(v):.1f}" stroke="#e5e5e5"/>')
            p.append(text(x0 - 8, py(v) + 4, v, 11, "#666666", "end"))
        v = xmin
        while v <= xmax:
            p.append(text(px(v), y0 + h + 18, v, 11, "#666666", "middle"))
            v += step
        p.append(f'<line x1="{x0}" y1="{y0 + h}" x2="{x0 + w}" y2="{y0 + h}" stroke="#999999"/>')
        p.append(text(x0 + w / 2, y0 + h + 42, label, 12, "#666666", "middle"))
        pts = []
        for c in ordered:
            if not pts or pts[-1] != (c[key], c["resolved"]):
                pts.append((c[key], c["resolved"]))
        p.append('<polyline fill="none" stroke="#7a7a7a" stroke-width="2" points="' +
                 " ".join(f"{px(a):.1f},{py(b):.1f}" for a, b in pts) + '"/>')
        for a, b in pts:
            p.append(f'<circle cx="{px(a):.1f}" cy="{py(b):.1f}" r="4" fill="#7a7a7a" stroke="white" stroke-width="1.5"/>')
        # Always Qwen as an open square (no exploration or routing overhead).
        qx, qy = px(always_qwen[key]), py(always_qwen["resolved"])
        p.append(f'<rect x="{qx - 6:.1f}" y="{qy - 6:.1f}" width="12" height="12" fill="white" stroke="#191919" stroke-width="2"/>')
        p.append(text(qx, qy - 14, f"Always Qwen ({always_qwen['resolved']})", 11, anchor="middle"))
        # t = 0.64 and Laya's own choice.
        mx, my = px(marked[key]), py(marked["resolved"])
        p.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="7" fill="white" stroke="#257de0" stroke-width="2.5"/>')
        p.append(f'<line x1="{mx:.1f}" y1="{my:.1f}" x2="{mx - 24:.1f}" y2="{my - 30:.1f}" stroke="#7a7a7a"/>')
        p.append(text(mx - 28, my - 34, f"t = 0.64 ({marked['resolved']}, {marked[key]:.2f}{unit})", 11, anchor="end"))
        ox, oy = px(original[key]), py(original["resolved"])
        p.append(f'<circle cx="{ox:.1f}" cy="{oy:.1f}" r="7" fill="#257de0" stroke="white" stroke-width="2"/>')
        p.append(f'<line x1="{ox:.1f}" y1="{oy:.1f}" x2="{ox + 20:.1f}" y2="{oy + 40:.1f}" stroke="#7a7a7a"/>')
        p.append(text(ox + 24, oy + 52, f"t = 0.50, Laya's choice ({original['resolved']}, {original[key]:.2f}{unit})", 11, weight="bold"))
    p.append("</svg>")
    return "\n".join(p)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    for a in ("--results", "--laya-report", "--laya-issue", "--out-md", "--out-json", "--out-svg"):
        ap.add_argument(a, required=True)
    a = ap.parse_args(argv)
    for path in (a.out_md, a.out_json, a.out_svg):
        if os.path.exists(path):
            fail(f"{path} already exists")
    #pt = json.load(open(a.results))["per_task"]
    results = json.load(open(a.results))
    pt = results["per_task"]
    q, g = pt["Always Qwen"], pt["Always Gemma"]
    rep = load_decisions(a.laya_report, pt[LAYA])
    iss = load_decisions(a.laya_issue, pt[ISSUE])

    # Reports that were invalid have no Laya decision. They went to Qwen by the default fallback.
          
    report_fallbacks = set(pt[LAYA]) - set(rep)
    expected_fallbacks = results["fallbacks"][LAYA]

    if len(report_fallbacks) != 6 or report_fallbacks != set(expected_fallbacks):
        fail("Invalid-report fallback tasks differ from main results")

    if len(iss) != 50 or set(iss) != set(pt[ISSUE]):
        fail("Issue-only task coverage differs from main results")

    if {t for t, d in iss.items() if d["fallback"]} != set(results["fallbacks"][ISSUE]):
        fail("Issue-only fallbacks differ from main results")

    for t in sorted(report_fallbacks):
        rep[t] = {"fallback": True, "choice": QWEN, "reason": expected_fallbacks[t]}    

    curve = threshold_curve(rep, pt)
    original = next(c for c in curve if c["threshold"] == 0.50)
    # The rule P(gemma) >= 0.50 must give Laya's own choices and the published numbers.
    if any((rep[t]["p_gemma"] >= 0.50) != (rep[t]["choice"] == GEMMA) for t in rep if not rep[t]["fallback"]):
        fail("threshold 0.50 does not reproduce Laya's choices")
    # Task by task: at t = 0.50 every task must get the model it got in the main table.
    assign = {i: (GEMMA if (not rep[i]["fallback"] and rep[i]["p_gemma"] >= 0.50) else QWEN) for i in pt[LAYA]}
    mismatch = [i for i in pt[LAYA] if assign[i] != pt[LAYA][i]["model"]]
    if mismatch:
        fail(f"threshold 0.50 assigns a different model on {mismatch}")
    lr = pt[LAYA].values()
    pub = (sum(r["solved"] for r in lr), round(sum(r["tokens"] for r in lr) / 1e6, 2), round(sum(r["sec"] for r in lr) / 3600, 2))
    if (original["resolved"], original["tokens_M"], original["hours"]) != pub:
        fail(f"threshold 0.50 gives {original}, main results give {pub}")

    out = {"note": "Supplementary post hoc analyses after the advisor's feedback on 15 Dec. D13 and the main results are unchanged.",
           "decisions": {}, "confidence": {}, "thresholds": curve}
    for name, dec in (("with report", rep), ("issue only", iss)):
        counts, fbs, fewer = decision_table(dec, q, g)
        out["decisions"][name] = {"laya_decisions": sum(counts.values()),
                                  "categories": {CATEGORY[k]: v for k, v in counts.items()},
                                  "both_solved_gemma_used_fewer_tokens": {"gemma chosen": fewer[GEMMA], "qwen chosen": fewer[QWEN]},
                                  "fallbacks_by_outcome": fbs}
        vals = [d for d in dec.values() if not d["fallback"]]
        pg = sorted(d["p_gemma"] for d in vals)
        out["confidence"][name] = {
#            "p_gemma_min": pg[0], "p_gemma_max": pg[-1], "p_gemma_median": pg[len(pg) // 2],
            "p_gemma_min": pg[0], "p_gemma_max": pg[-1], "p_gemma_median": median(pg),
            "answer_confidence_max": max(d["answer_confidence"] for d in vals),
            "confidence_max": max(d["confidence"] for d in vals),
            "bands": bands(dec, q, g)}

    md = ["# Routing analyses (supplementary, post hoc)", "",
          "Added after the advisor's feedback on 15 Dec. Only existing results are used and no model was called. D13 and docs/main_results.md are unchanged.", "",
          "## 1. Routing decisions", "",
          "Each Laya decision compared with what Qwen and Gemma actually did on that task (from the main runs). Tasks with an invalid exploration report had no Laya decision and are listed apart.", ""]
    for name in ("with report", "issue only"):
        d = out["decisions"][name]
        md += [f"Laya {name}: {d['laya_decisions']} decisions", "", "| Case | Tasks |", "|---|---|"]
        md += [f"| {k} | {v} |" for k, v in d["categories"].items()]
        lost = sum(v for k, v in d["categories"].items() if "task lost" in k)
        f = d["both_solved_gemma_used_fewer_tokens"]
        md += ["", f"Routing errors that lost a task: {lost}.",
               f"Where both models solved the task, Gemma's repair used fewer tokens than Qwen's in {f['gemma chosen']} of the "
               f"Gemma-chosen cases and {f['qwen chosen']} of the Qwen-chosen cases.",
               "Fallbacks to Qwen by outcome: " + ", ".join(f"{k} {v}" for k, v in d["fallbacks_by_outcome"].items()) + ".", ""]
    md += ["## 2. Laya's probabilities and confidence", "",
           "answer_confidence is Laya's probability for the chosen model. confidence is Laya's own measure (1 minus normalized entropy). Neither is assumed to be calibrated.", ""]
    for name in ("with report", "issue only"):
        c = out["confidence"][name]
        md += [f"Laya {name}: Gemma probability from {c['p_gemma_min']:.3f} to {c['p_gemma_max']:.3f} (median {c['p_gemma_median']:.3f}). "
               f"Highest answer_confidence {c['answer_confidence_max']:.3f}, highest confidence {c['confidence_max']:.4f}.", "",
               "| answer_confidence band | Tasks | Routing errors | Resolved | Resolved rate |", "|---|---|---|---|---|"]
        md += [f"| {b['band']} | {b['tasks']} | {b['routing_errors']} | {b['resolved']} | {'' if b['resolved_rate'] is None else b['resolved_rate']} |"
               for b in c["bands"]]
        md += [""]
    md += ["No clear relationship between the confidence band and the resolved rate was observed. The groups are small.", "",
           "## 3. Threshold curve", "",
           "Gemma if Laya's Gemma probability is at least t, otherwise Qwen. Invalid reports always go to Qwen, and the exploration and routing overhead is the same as in the main table at every t. "
           "Thresholds: 0, then 0.30 to 0.75 in steps of 0.01, then one value above every probability. "
           "t = 0.50 gives Laya's own choices: the script checks that every one of the 50 tasks gets the same model as in the main table and that the totals match the published row. "
           "t = 0.64 is marked in the figure because it was noticed after seeing these results. It would need checking on new tasks before it could be used. "
           "No threshold is recommended, because every t is measured on the same 50 tasks.", "",
           "| t | To Gemma | Resolved | Tokens (M) | Time (h) |", "|---|---|---|---|---|"]
    seen = set()
    for c in curve:
        key = (c["to_gemma"], c["resolved"], c["tokens_M"])
        if key in seen and c["threshold"] not in (0.0, 0.50, 1.01):
            continue
        seen.add(key)
        label = "above all" if c["threshold"] > 1 else f"{c['threshold']:.2f}"
        md.append(f"| {label} | {c['to_gemma']} | {c['resolved']} | {c['tokens_M']:.2f} | {c['hours']:.2f} |")
    md += ["", "Rows with the same result as the row above are left out. The full curve is in docs/routing_analysis.json.", "",
           "![Threshold curve](figures/thresholds.svg)"]
    os.makedirs(os.path.dirname(a.out_svg) or ".", exist_ok=True)
    with open(a.out_json, "x") as f:
        json.dump(out, f, indent=2)
    with open(a.out_md, "x") as f:
        f.write("\n".join(md) + "\n")
    with open(a.out_svg, "x") as f:
        marked = next(c for c in curve if c["threshold"] == 0.64)
        aq = pt["Always Qwen"].values()
        always_qwen = {"resolved": sum(r["solved"] for r in aq), "tokens_M": round(sum(r["tokens"] for r in aq) / 1e6, 2),
                       "hours": round(sum(r["sec"] for r in aq) / 3600, 2)}
        f.write(curve_svg(curve, original, marked, always_qwen) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()

"""Draw the four result figures from the committed results.

Figures (SVG, plain Python, no plotting library needed):
1. comparison.svg: resolved tasks, tokens and time per policy as bar charts.
2. tradeoff.svg: resolved tasks against tokens and against time, one point per policy.
3. matched_random.svg: histogram of the 10,000 repeated matched random draws (post hoc),
   rebuilt with the committed code and seed and checked against docs/supplementary_results.json.
4. ablation.svg: Laya with report against Laya with issue text only, with repair cost and
   exploration and routing overhead shown apart.

Totals are recomputed from the per-task rows in docs/main_results.json, the same way as the main table.
Output files must not exist yet.

Run from the repository root:
PYTHONPATH=src python3 benchmarks/plot_results.py --results docs/main_results.json \
  --supplementary docs/supplementary_results.json --out-dir docs/figures
"""
import argparse
import json
import os
import sys

from stage_routing import supplementary as S

# Colours and fonts shared by all figures.
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#7a7a7a"
TEXT, MUTED, GRID, AXIS = "#191919", "#666666", "#e5e5e5", "#999999"
FONT = 'font-family="Helvetica, Arial, sans-serif"'
LAYA, ISSUE, ORACLE = "Laya with report", "Laya, issue only (ablation)", "Token-oracle (bound)"
# Policies shown, in table order, with the names used in the figures.
SHOWN = [
    ("Always Qwen", "Always Qwen"),
    ("Always Gemma", "Always Gemma"),
    ("Random (p = 0.5)", "Random"),
    ("Matched random", "Matched random (single draw)"),
    ("One-file rule", "One-file rule"),
    ("Laya with report", "Laya with report"),
    ("Laya, issue only (ablation)", "Laya, issue only"),
    ("Token-oracle (bound)", "Token oracle (bound)"),
]
ORACLE_NOTE = "The token oracle uses known outcomes and excludes exploration and routing overhead."


def text(x, y, s, size=12, color=TEXT, anchor="start", weight="normal"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" {FONT} font-size="{size}" fill="{color}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{s}</text>')


def svg(w, h, title, heading, notes):
    """Start of an SVG figure with a white background, a heading and note lines."""
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
             f"<title>{title}</title>", f'<rect width="{w}" height="{h}" fill="white"/>',
             text(30, 32, heading, 16, TEXT, "start", "bold")]
    for i, line in enumerate(notes):
        parts.append(text(30, 55 + i * 18, line, 12, MUTED))
    return parts


def totals(results):
    """Resolved tasks, tokens (M) and time (h) per policy, from the per-task rows."""
    out = {}
    for name, short in SHOWN:
        rows = results["per_task"][name].values()
        if any(r["tokens"] is None or r["sec"] is None for r in rows):
            sys.exit(f"STOP: {name} has missing tokens or time")
        out[name] = {"short": short, "resolved": sum(1 for r in rows if r["solved"]),
                     "tokens": sum(r["tokens"] for r in rows) / 1e6,
                     "hours": sum(r["sec"] for r in rows) / 3600, "n": len(rows)}
    return out


# 1. Comparison bar charts.

def bars_panel(t, key, title, fmt, x0, y0, w, row_h, vmax, step):
    parts = [text(x0, y0 - 14, title, 12, MUTED, "start", "bold")]
    bottom = y0 + row_h * len(t)
    v = 0
    while v <= vmax + 1e-9:
        x = x0 + v / vmax * w
        parts.append(f'<line x1="{x:.1f}" y1="{y0 - 4}" x2="{x:.1f}" y2="{bottom}" stroke="{GRID}"/>')
        parts.append(text(x, bottom + 16, f"{v:g}", 11, MUTED, "middle"))
        v += step
    for i, (name, d) in enumerate(t.items()):
        y = y0 + i * row_h
        bw = d[key] / vmax * w
        color = BLUE if name == LAYA else GREY
        opacity = ' fill-opacity="0.35"' if name == ORACLE else ""
        parts.append(f'<rect x="{x0}" y="{y + 4:.1f}" width="{bw:.1f}" height="{row_h - 10}" rx="4" fill="{color}"{opacity}/>')
        parts.append(text(x0 + bw + 6, y + row_h / 2 + 4, fmt.format(d[key]), 11, TEXT))
    parts.append(f'<line x1="{x0}" y1="{y0 - 4}" x2="{x0}" y2="{bottom}" stroke="{AXIS}"/>')
    return parts


def comparison_svg(t):
    row_h, top = 30, 120
    w, h = 1040, top + row_h * len(t) + 50
    parts = svg(w, h, "Resolved tasks, tokens and time per routing policy",
                "Routing policies on 50 tasks (exploration and routing overhead included)",
                ["Laya with report in blue. " + ORACLE_NOTE])
    for i, (name, d) in enumerate(t.items()):
        weight = "bold" if name == LAYA else "normal"
        parts.append(text(205, top + i * row_h + row_h / 2 + 4, d["short"], 12, TEXT, "end", weight))
    parts += bars_panel(t, "resolved", "Resolved tasks (of 50)", "{:.0f}", 220, top, 220, row_h, 50, 10)
    parts += bars_panel(t, "tokens", "Tokens (millions)", "{:.2f}", 500, top, 220, row_h, 120, 20)
    parts += bars_panel(t, "hours", "Time (hours)", "{:.2f}", 780, top, 220, row_h, 12, 2)
    parts.append("</svg>")
    return "\n".join(parts)


# 2. Trade-off scatter plots.

def scatter_panel(t, key, xlabel, x0, y0, w, h, xmin, xmax, xstep, labels):
    """One scatter panel: x = key (tokens or hours), y = resolved tasks (axis from 15 to 45)."""
    ymin, ymax = 15, 45
    parts = []
    def px(v): return x0 + (v - xmin) / (xmax - xmin) * w
    def py(v): return y0 + h - (v - ymin) / (ymax - ymin) * h
    for v in range(ymin, ymax + 1, 5):
        parts.append(f'<line x1="{x0}" y1="{py(v):.1f}" x2="{x0 + w}" y2="{py(v):.1f}" stroke="{GRID}"/>')
        parts.append(text(x0 - 8, py(v) + 4, v, 11, MUTED, "end"))
    v = xmin
    while v <= xmax + 1e-9:
        parts.append(text(px(v), y0 + h + 18, f"{v:g}", 11, MUTED, "middle"))
        v += xstep
    parts.append(f'<line x1="{x0}" y1="{y0 + h}" x2="{x0 + w}" y2="{y0 + h}" stroke="{AXIS}"/>')
    parts.append(text(x0 + w / 2, y0 + h + 40, xlabel, 12, MUTED, "middle"))
    marks, words = [], []
    for name, d in t.items():
        cx, cy = px(d[key]), py(d["resolved"])
        dx, dy, anchor = labels.get(name, (10, 4, "start"))
        lx, ly = cx + dx, cy + dy
        if abs(dx) > 14 or abs(dy) > 14:
            # Thin leader line from the point towards the label.
            ex = lx + (4 if anchor == "start" else -4 if anchor == "end" else 0)
            marks.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ex:.1f}" y2="{ly - 4:.1f}" stroke="{GREY}" stroke-width="1"/>')
        if name == ORACLE:
            marks.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="white" stroke="{GREY}" stroke-width="2"/>')
        else:
            color = BLUE if name == LAYA else GREY
            marks.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="{color}" stroke="white" stroke-width="2"/>')
        weight = "bold" if name == LAYA else "normal"
        tx = lx + (6 if anchor == "start" else -6 if anchor == "end" else 0)
        short = d["short"].replace(" (single draw)", "")
        words.append(text(tx, ly, f'{short} ({d["resolved"]})', 11, TEXT, anchor, weight))
        if short != d["short"]:
            words.append(text(tx, ly + 13, "single draw", 10, MUTED, anchor))
    return parts + marks + words


def tradeoff_svg(t):
    parts = svg(1000, 520, "Resolved tasks against tokens and time per routing policy",
                "Repair success versus computational efficiency (50 tasks)",
                ["Up and to the left is better. Laya with report in blue. Exploration and routing overhead included.",
                 ORACLE_NOTE])
    parts.append(text(30, 112, "Resolved tasks (of 50)", 12, MUTED))
    # Label offsets per policy (dx, dy, anchor), chosen so labels do not overlap.
    tok = {"Always Qwen": (-10, 4, "end"), "Always Gemma": (10, 4, "start"),
           "Random (p = 0.5)": (-30, -34, "end"), "Laya with report": (-30, 34, "end"),
           "Laya, issue only (ablation)": (0, -50, "middle"), "Matched random": (40, -34, "start"),
           "One-file rule": (40, 30, "start"), "Token-oracle (bound)": (10, 4, "start")}
    hrs = {"Always Qwen": (-10, 4, "end"), "Always Gemma": (10, 4, "start"),
           "Matched random": (-30, -34, "end"), "Laya with report": (-30, 34, "end"),
           "Laya, issue only (ablation)": (10, -50, "middle"), "Random (p = 0.5)": (40, -24, "start"),
           "One-file rule": (40, 30, "start"), "Token-oracle (bound)": (-10, 4, "end")}
    parts += scatter_panel(t, "tokens", "Tokens (millions)", 70, 130, 390, 300, 20, 110, 10, tok)
    parts += scatter_panel(t, "hours", "Time (hours)", 570, 130, 390, 300, 3, 11, 1, hrs)
    parts.append("</svg>")
    return "\n".join(parts)


# 3. Matched random histogram.

def matched_random_svg(results, supp):
    rows = results["per_task"]
    ids = sorted(rows[S.QWEN])
    gemma_model = rows[S.GEMMA][ids[0]]["model"]
    k = sum(1 for t in ids if rows[S.LAYA][t]["model"] == gemma_model)
    res, _, _ = S.simulate(rows[S.QWEN], rows[S.GEMMA], ids, k)
    # The draws must match the committed supplementary results exactly.
    ref = supp["matched_random_simulation"]
    spread = S.spread(res)
    if (ref["seed"], ref["draws"], ref["tasks_to_gemma"]) != (S.SIM_SEED, len(res), k) or \
            abs(spread["mean"] - ref["resolved"]["mean"]) > 1e-9 or \
            (spread["low"], spread["high"]) != (ref["resolved"]["low"], ref["resolved"]["high"]):
        sys.exit("STOP: rebuilt draws do not match docs/supplementary_results.json")
    laya = ref["resolved"]["laya"]
    counts = {v: res.count(v) for v in range(min(res), max(res) + 1)}
    x0, y0, w, h = 90, 130, 820, 300
    lo, hi = min(counts) - 1, max(counts) + 1
    cmax = max(counts.values())
    top = (cmax // 500 + 1) * 500
    def px(v): return x0 + (v - lo) / (hi - lo + 1) * w
    bw = w / (hi - lo + 1)
    def py(c): return y0 + h - c / top * h
    parts = svg(1000, 520, "Resolved tasks in 10,000 matched random draws",
                f"Matched random repeated {len(res):,} times (post hoc analysis)",
                [f"Each draw sends {k} tasks to Gemma and the rest to Qwen. Random draws shown without exploration or routing overhead.",
                 f"Seed {S.SIM_SEED}, same draws as docs/supplementary_results.md. Mean {spread['mean']:.1f}, 95% empirical range {spread['low']} to {spread['high']}, Laya with report {laya}."])
    c = 0
    while c <= top:
        parts.append(f'<line x1="{x0}" y1="{py(c):.1f}" x2="{x0 + w}" y2="{py(c):.1f}" stroke="{GRID}"/>')
        parts.append(text(x0 - 8, py(c) + 4, f"{c:,}", 11, MUTED, "end"))
        c += 500
    parts.append(text(30, 112, "Number of draws", 12, MUTED))
    # Shaded 95% empirical range.
    parts.append(f'<rect x="{px(spread["low"]):.1f}" y="{y0}" width="{px(spread["high"]) + bw - px(spread["low"]):.1f}" '
                 f'height="{h}" fill="{GREY}" fill-opacity="0.08"/>')
    for v, n in counts.items():
        parts.append(f'<rect x="{px(v) + 2:.1f}" y="{py(n):.1f}" width="{bw - 4:.1f}" height="{y0 + h - py(n):.1f}" rx="3" fill="{GREY}"/>')
    for v in range(lo, hi + 1):
        parts.append(text(px(v) + bw / 2, y0 + h + 18, v, 11, MUTED, "middle"))
    parts.append(f'<line x1="{x0}" y1="{y0 + h}" x2="{x0 + w}" y2="{y0 + h}" stroke="{AXIS}"/>')
    parts.append(text(x0 + w / 2, y0 + h + 42, "Resolved tasks (of 50) per draw", 12, MUTED, "middle"))
    # Laya line and mean line.
    lx = px(laya) + bw / 2
    mx = px(spread["mean"]) + bw / 2
    parts.append(f'<line x1="{lx:.1f}" y1="{y0 - 6}" x2="{lx:.1f}" y2="{y0 + h}" stroke="{BLUE}" stroke-width="2"/>')
    parts.append(text(lx + 6, y0 + 8, f"Laya with report: {laya}", 12, TEXT, "start", "bold"))
    parts.append(f'<line x1="{mx:.1f}" y1="{y0 + 20}" x2="{mx:.1f}" y2="{y0 + h}" stroke="{TEXT}" stroke-width="1.5" stroke-dasharray="5,4"/>')
    parts.append(f'<line x1="{mx:.1f}" y1="{y0 - 6}" x2="{mx:.1f}" y2="{y0 + 20}" stroke="{TEXT}" stroke-width="1.5" stroke-dasharray="5,4"/>')
    parts.append(text(mx - 6, y0 + 8, f"Mean of draws: {spread['mean']:.1f}", 12, TEXT, "end"))
    parts.append(text(px(spread["low"]) + 4, y0 + 40, f"95% empirical range", 11, MUTED))
    parts.append(text(px(spread["low"]) + 4, y0 + 54, f"{spread['low']} to {spread['high']}", 11, MUTED))
    parts.append("</svg>")
    return "\n".join(parts)


# 4. Ablation: Laya with report against Laya with issue text only.

def ablation_svg(results):
    pt = results["per_task"]
    data = []
    for name, short in ((LAYA, "Laya with report"), (ISSUE, "Laya, issue only")):
        rows = pt[name].values()
        for k in ("repair_tokens", "overhead_tokens", "repair_sec", "overhead_sec"):
            if any(r[k] is None for r in rows):
                sys.exit(f"STOP: {name} has missing {k}")
        data.append({"short": short, "resolved": sum(1 for r in rows if r["solved"]),
                     "rt": sum(r["repair_tokens"] for r in rows) / 1e6,
                     "ot": sum(r["overhead_tokens"] for r in rows) / 1e6,
                     "rs": sum(r["repair_sec"] for r in rows) / 3600,
                     "os": sum(r["overhead_sec"] for r in rows) / 3600})
    parts = svg(1000, 330, "Ablation: Laya with the exploration report against Laya with the issue text only",
                "Ablation: Laya with report against Laya with issue text only (50 tasks)",
                ["Repair cost and exploration and routing overhead shown apart. Overhead with the report includes Gemma exploration and Laya calls.",
                 "Issue-only overhead is almost only Laya call cost."])
    # Legend for the two segments.
    parts.append(f'<rect x="30" y="96" width="12" height="12" rx="2" fill="{GREY}"/>')
    parts.append(text(48, 106, "Repair", 12, TEXT))
    parts.append(f'<rect x="110" y="96" width="12" height="12" rx="2" fill="{ORANGE}"/>')
    parts.append(text(128, 106, "Exploration and routing overhead", 12, TEXT))
    top, row_h = 150, 56
    for i, d in enumerate(data):
        y = top + i * row_h
        parts.append(text(185, y + 22, d["short"], 12, TEXT, "end", "bold"))
        parts.append(text(185, y + 38, f'Resolved {d["resolved"]} of 50', 11, MUTED, "end"))
    for key_r, key_o, title, vmax, step, x0, unit in (("rt", "ot", "Tokens (millions)", 80, 20, 210, "M"),
                                                     ("rs", "os", "Time (hours)", 8, 2, 610, " h")):
        w = 300
        parts.append(text(x0, top - 18, title, 12, MUTED, "start", "bold"))
        bottom = top + row_h * len(data)
        v = 0
        while v <= vmax + 1e-9:
            x = x0 + v / vmax * w
            parts.append(f'<line x1="{x:.1f}" y1="{top - 6}" x2="{x:.1f}" y2="{bottom}" stroke="{GRID}"/>')
            parts.append(text(x, bottom + 16, f"{v:g}", 11, MUTED, "middle"))
            v += step
        for i, d in enumerate(data):
            y = top + i * row_h + 8
            r_w = d[key_r] / vmax * w
            o_w = d[key_o] / vmax * w
            parts.append(f'<rect x="{x0}" y="{y}" width="{r_w:.1f}" height="34" fill="{GREY}"/>')
            # 2 px white gap between the two segments.
            parts.append(f'<rect x="{x0 + r_w + 2:.1f}" y="{y}" width="{max(o_w - 2, 1):.1f}" height="34" rx="3" fill="{ORANGE}"/>')
            total = d[key_r] + d[key_o]
            parts.append(text(x0 + r_w + o_w + 6, y + 15, f"{total:.2f}{unit}", 11, TEXT, "start", "bold"))
            small = d[key_o] < 0.01
            parts.append(text(x0 + r_w + o_w + 6, y + 30,
                              "overhead under 0.01" + unit if small else f"overhead {d[key_o]:.2f}{unit}", 11, MUTED))
        parts.append(f'<line x1="{x0}" y1="{top - 6}" x2="{x0}" y2="{bottom}" stroke="{AXIS}"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", required=True)
    ap.add_argument("--supplementary", required=True)
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args(argv)
    names = ("comparison.svg", "tradeoff.svg", "matched_random.svg", "ablation.svg")
    outs = [os.path.join(a.out_dir, n) for n in names]
    for p in outs:
        if os.path.exists(p):
            sys.exit(f"STOP: {p} already exists")
    results = json.load(open(a.results))
    supp = json.load(open(a.supplementary))
    t = totals(results)
    figures = (comparison_svg(t), tradeoff_svg(t), matched_random_svg(results, supp), ablation_svg(results))
    os.makedirs(a.out_dir, exist_ok=True)
    for p, s in zip(outs, figures):
        with open(p, "x") as f:
            f.write(s + "\n")
        print("written:", p)
    for d in t.values():
        print(f'{d["short"]:30} {d["resolved"]}/{d["n"]}  {d["tokens"]:.2f}M  {d["hours"]:.2f} h')


if __name__ == "__main__":
    main()

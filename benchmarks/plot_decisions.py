"""Draw the routing decision matrix from docs/routing_analysis.json.

One figure with two panels: Laya with report and Laya with issue text only.
Rows are the model that was chosen (or the fallback to Qwen), columns are what both models
actually did on the task in the main runs. Each cell shows the number of tasks.
Orange cells are routing errors that lost a task. Blue cells are tasks where only the chosen model solved it.
Dark grey cells are fallback tasks where the outcome depended on the model, since a fallback is automatic and not a Laya choice.
The output file must not exist yet.

Run from the repository root:
python3 benchmarks/plot_decisions.py --analysis docs/routing_analysis.json --out docs/figures/decision_matrix.svg
"""
import argparse
import json
import os
import sys

BLUE, ORANGE, GREY, LIGHT, TEXT, MUTED = "#257de0", "#f47230", "#7a7a7a", "#ececec", "#191919", "#666666"
FONT = 'font-family="Helvetica, Arial, sans-serif"'
COLUMNS = [("both", "Both models solve"), ("qwen only", "Only Qwen solves"),
           ("gemma only", "Only Gemma solves"), ("neither", "Neither solves")]


def text(x, y, s, size=12, color=TEXT, anchor="start", weight="normal"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" {FONT} font-size="{size}" fill="{color}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{s}</text>')


def rows_for(d):
    """Counts per row and column from one decisions block of routing_analysis.json."""
    c = d["categories"]
    gemma = {"both": c["Gemma chosen, both models solve"],
             "gemma only": c["Gemma chosen, only Gemma solves: right"],
             "qwen only": c["Gemma chosen, only Qwen solves: routing error, task lost"],
             "neither": c["Gemma chosen, neither solves: no loss"]}
    qwen = {"both": c["Qwen chosen, both models solve"],
            "qwen only": c["Qwen chosen, only Qwen solves: right"],
            "gemma only": c["Qwen chosen, only Gemma solves: routing error, task lost"],
            "neither": c["Qwen chosen, neither solves: no loss"]}
    return [("Laya chose Gemma", "gemma", gemma), ("Laya chose Qwen", "qwen", qwen),
            ("Fallback to Qwen", "fallback", d["fallbacks_by_outcome"])]


def cell_colour(row, col):
    if row == "fallback":
        return (GREY, "white") if col in ("qwen only", "gemma only") else (LIGHT, TEXT)
    if (row == "gemma" and col == "qwen only") or (row == "qwen" and col == "gemma only"):
        return ORANGE, "white"
    if (row == "gemma" and col == "gemma only") or (row == "qwen" and col == "qwen only"):
        return BLUE, "white"
    return LIGHT, TEXT


def panel(title, rows, x0, y0):
    cw, ch, lw = 96, 58, 130
    p = [text(x0, y0 - 52, title, 13, TEXT, "start", "bold")]
    for j, (_, label) in enumerate(COLUMNS):
        words = label.split(" ", 1)
        p.append(text(x0 + lw + j * cw + cw / 2, y0 - 26, words[0], 11, MUTED, "middle"))
        p.append(text(x0 + lw + j * cw + cw / 2, y0 - 12, words[1], 11, MUTED, "middle"))
    for i, (label, key, counts) in enumerate(rows):
        y = y0 + i * ch
        total = sum(counts.values())
        p.append(text(x0 + lw - 10, y + ch / 2 - 2, label, 12, TEXT, "end", "bold"))
        p.append(text(x0 + lw - 10, y + ch / 2 + 13, f"{total} tasks", 11, MUTED, "end"))
        for j, (col, _) in enumerate(COLUMNS):
            fill, ink = cell_colour(key, col)
            # Empty cells are drawn faint so they do not draw the eye.
            fade = ' fill-opacity="0.25"' if counts[col] == 0 and fill != LIGHT else ""
            if fade:
                ink = TEXT
            x = x0 + lw + j * cw
            p.append(f'<rect x="{x + 2:.1f}" y="{y + 2:.1f}" width="{cw - 4}" height="{ch - 4}" rx="4" fill="{fill}"{fade}/>')
            p.append(text(x + cw / 2, y + ch / 2 + 7, counts[col], 20, ink, "middle", "bold"))
    return p


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--analysis", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if os.path.exists(a.out):
        sys.exit(f"STOP: {a.out} already exists")
    d = json.load(open(a.analysis))["decisions"]
    rep, iss = rows_for(d["with report"]), rows_for(d["issue only"])
    for name, rows in (("with report", rep), ("issue only", iss)):
        n = sum(sum(c.values()) for _, _, c in rows)
        if n != 50:
            sys.exit(f"STOP: {name} covers {n} tasks, expected 50")
    W, H = 1110, 380
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         "<title>Routing decisions against what both models did on each task</title>",
         f'<rect width="{W}" height="{H}" fill="white"/>',
         text(30, 32, "Routing decisions against the actual outcome of both models (50 tasks, post hoc)", 16, TEXT, "start", "bold"),
         text(30, 55, "Rows: the model Laya chose, or the fallback to Qwen. Columns: what Qwen and Gemma did on the task in the main runs.", 12, MUTED),
         f'<rect x="30" y="68" width="12" height="12" rx="2" fill="{BLUE}"/>',
         text(48, 78, "only the chosen model solves", 12, TEXT),
         f'<rect x="240" y="68" width="12" height="12" rx="2" fill="{ORANGE}"/>',
         text(258, 78, "routing error, task lost", 12, TEXT),
         f'<rect x="420" y="68" width="12" height="12" rx="2" fill="{LIGHT}"/>',
         text(438, 78, "choice made no difference to repair success", 12, TEXT),
         f'<rect x="730" y="68" width="12" height="12" rx="2" fill="{GREY}"/>',
         text(748, 78, "fallback to Qwen, not a Laya choice", 12, TEXT)]
    p += panel("Laya with report", rep, 30, 170)
    p += panel("Laya with issue text only (ablation)", iss, 570, 170)
    p.append("</svg>")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "x") as f:
        f.write("\n".join(p) + "\n")
    print("written:", a.out)


if __name__ == "__main__":
    main()

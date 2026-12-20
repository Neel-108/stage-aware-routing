"""Draw the simplified routing decision matrix for Laya with report.

Reads docs/routing_analysis.json and groups its existing categories into three columns:
Gemma solved (both models or only Gemma), only Qwen solved, neither solved. No new numbers.
Rows are Laya's choice of Gemma, Laya's choice of Qwen, and the fallback to Qwen for invalid reports.
The output file must not exist yet.

Run from the repository root:
python3 benchmarks/plot_simple_matrix.py --analysis docs/routing_analysis.json --out docs/figures/decision_matrix_simple.svg
"""
import argparse, json, os, sys

BLUE, ORANGE, GREY, LIGHT, TEXT, MUTED = "#257de0", "#f47230", "#7a7a7a", "#ececec", "#191919", "#666666"
FONT = 'font-family="Helvetica, Arial, sans-serif"'


def t(x, y, s, size=14, color=TEXT, anchor="middle", weight="normal"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" {FONT} font-size="{size}" fill="{color}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{s}</text>')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--analysis", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if os.path.exists(a.out):
        sys.exit(f"STOP: {a.out} already exists")
    d = json.load(open(a.analysis))["decisions"]["with report"]
    c, fb = d["categories"], d["fallbacks_by_outcome"]
    # Columns: Gemma solved (both or only Gemma), only Qwen solved, neither solved.
    rows = [
        ("Laya chose Gemma", [
            (c["Gemma chosen, both models solve"] + c["Gemma chosen, only Gemma solves: right"], BLUE, "correct"),
            (c["Gemma chosen, only Qwen solves: routing error, task lost"], ORANGE, "lost tasks"),
            (c["Gemma chosen, neither solves: no loss"], LIGHT, "")]),
        ("Laya chose Qwen", [
            (c["Qwen chosen, both models solve"] + c["Qwen chosen, only Gemma solves: routing error, task lost"],
             "#fbd3bf", "unnecessary Qwen selections"),
            (c["Qwen chosen, only Qwen solves: right"], BLUE, "correct"),
            (c["Qwen chosen, neither solves: no loss"], LIGHT, "")]),
        ("Fallback to Qwen", [
            (fb["both"] + fb["gemma only"], LIGHT, ""),
            (fb["qwen only"], GREY, ""),
            (fb["neither"], LIGHT, "")]),
    ]
    if c["Qwen chosen, only Gemma solves: routing error, task lost"] or fb["gemma only"]:
        sys.exit("STOP: a Qwen choice lost a task; this layout does not show that case")
    total = sum(n for _, cells in rows for n, _, _ in cells)
    if total != 50:
        sys.exit(f"STOP: {total} tasks, expected 50")
    cols = ["Gemma solved", "Only Qwen solved", "Neither solved"]
    W, H, x0, y0, lw, cw, ch = 900, 470, 40, 150, 190, 220, 86
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         "<title>Simplified routing decision matrix, Laya with report</title>",
         f'<rect width="{W}" height="{H}" fill="white"/>',
         t(x0, 38, "Simplified routing decision matrix: Laya with report (50 tasks)", 20, TEXT, "start", "bold"),
         t(x0, 64, "Rows: what Laya chose. Columns: what happened when each model repaired the task (one run per model).", 13, MUTED, "start"),
         t(x0, 84, "Gemma solved includes tasks both models solved; Gemma used fewer tokens in each of those.", 13, MUTED, "start")]
    for j, name in enumerate(cols):
        p.append(t(x0 + lw + j * cw + cw / 2, y0 - 14, name, 15, TEXT, "middle", "bold"))
    for i, (label, cells) in enumerate(rows):
        y = y0 + i * ch
        p.append(t(x0 + lw - 14, y + ch / 2 + 5, label, 15, TEXT, "end", "bold"))
        for j, (n, fill, note) in enumerate(cells):
            x = x0 + lw + j * cw
            dark = fill in (BLUE, ORANGE, GREY)
            op = ' fill-opacity="0.25"' if n == 0 and fill != LIGHT else ""
            ink = "white" if dark and not op else TEXT
            p.append(f'<rect x="{x + 3}" y="{y + 3}" width="{cw - 6}" height="{ch - 6}" rx="6" fill="{fill}"{op}/>')
            if note:
                p.append(t(x + cw / 2, y + ch / 2 + 1, n, 28, ink, "middle", "bold"))
                p.append(t(x + cw / 2, y + ch / 2 + 24, note, 13, ink))
            else:
                p.append(t(x + cw / 2, y + ch / 2 + 10, n, 28, ink, "middle", "bold"))
    ly = y0 + 3 * ch + 30
    leg = [(BLUE, "correct choice"), (ORANGE, "task lost"), ("#fbd3bf", "Qwen chosen where Gemma solved"),
           (GREY, "successful fallback to Qwen")]
    x = x0
    for fill, name in leg:
        p.append(f'<rect x="{x}" y="{ly - 11}" width="13" height="13" rx="2" fill="{fill}"/>')
        p.append(t(x + 19, ly, name, 13, TEXT, "start"))
        x += 19 + len(name) * 7.2 + 26
    p.append("</svg>")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "x") as f:
        f.write("\n".join(p) + "\n")
    print("written:", a.out)


if __name__ == "__main__":
    main()

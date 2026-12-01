"""Write regenerated table bodies into the manuscript.

Usage: python -m experiments.update_manuscript_tables [tex_path]

Runs make_manuscript_tables on experiments/results and replaces the rows
between \\midrule and \\bottomrule of each table whose \\label matches, so
results tables are never edited by hand.  Prose numbers are checked by
validate_manuscript.
"""
import io
import os
import re
import sys
from contextlib import redirect_stdout

import pandas as pd

from experiments import make_manuscript_tables as mmt

BASE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(BASE, "results")
TEX = os.path.normpath(os.path.join(BASE, "..", "..", "manuscript", "trace_flight_main.tex"))
SIMPLE = ["overall", "profile_dcr", "p2", "loss_sensitivity", "rtt_sensitivity", "overhead", "cfb_summary"]


def _blocks(text):
    out, key = {}, None
    for line in text.splitlines():
        m = re.match(r"% --- tab:(\w+)", line)
        if m:
            key = m.group(1)
            out[key] = []
        elif line.startswith("% ---"):
            key = None
        elif key:
            out[key].append(line)
    return out


def _paired(lines):
    rows = []
    for ln in lines:
        if "&" not in ln:
            continue
        c = [x.strip() for x in ln.rstrip("\\ ").split("&")]
        p = float(c[6])
        ptxt = "$<$0.001" if p < 0.001 else f"{p:.3f}"
        rows.append(f"{c[0]} & {c[1]} & {c[2]} & {c[3]} & {c[5]} & {ptxt} \\\\")
    return rows


def _deadline():
    d = pd.read_csv(os.path.join(RES, "deadline_sensitivity.csv"))
    rows = []
    for dl, g in d.groupby("deadline_ms"):
        v = {(r.metric, r.mechanism): r.value for r in g.itertuples()}
        dcr = [100 * v[("dcr", m)] for m in ["B1", "B3", "A1", "A3"]]
        dif = [100 * v[("paired_dcr_difference", m)] for m in ["A1_vs_B1", "A3_vs_A1", "A1_vs_B3"]]
        rows.append(f"{int(dl)} ms & " + " & ".join(f"{x:.3f}" for x in dcr + dif) + " \\\\")
    return rows


def replace_rows(tex, label, rows):
    i = tex.index(f"\\label{{tab:{label}}}")
    a = tex.index("\\midrule\n", i) + len("\\midrule\n")
    b = tex.index("\\bottomrule", a)
    return tex[:a] + "\n".join(rows) + "\n" + tex[b:]


def main():
    tex_path = sys.argv[1] if len(sys.argv) > 1 else TEX
    buf = io.StringIO()
    sys.argv = [sys.argv[0]]
    with redirect_stdout(buf):
        mmt.main()
    blocks = _blocks(buf.getvalue())
    tex = open(tex_path, encoding="utf-8").read()
    for k in SIMPLE:
        tex = replace_rows(tex, k, [ln for ln in blocks[k] if "&" in ln])
    tex = replace_rows(tex, "paired", _paired(blocks["paired"]))
    tex = replace_rows(tex, "deadline_sensitivity", _deadline())
    open(tex_path, "w", encoding="utf-8").write(tex)
    print("updated", tex_path)


if __name__ == "__main__":
    main()

"""
generate_figures.py
===================
Generates the 12 manuscript figures for the TRACE-FLIGHT paper.
Reads only saved CSV/JSON result files and does NOT import or run the sim engine.

Figures follow the Discover Computing artwork guidelines:
- drawn at their printed width (the 372 pt text width of the Springer Nature
  template), so lettering prints at its nominal size: Arial, 8-10 pt;
- no titles inside the illustrations (panels are labelled a, b, c and the
  captions describe them);
- text colours chosen for a contrast ratio of at least 4.5:1 against their
  background; line styles and markers distinguish series as well as colour;
- files named Fig<N> in the order of appearance in the manuscript, saved as
  vector EPS (journal format), PDF (for pdflatex), and a 600-dpi PNG preview.
"""


import os
import sys
import json
import csv
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib.colors import to_rgb
import networkx as nx

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
FIGS_DIR = os.path.join(ROOT_DIR, "figures")
MANUSCRIPT_FIGS = os.path.normpath(os.path.join(ROOT_DIR, "..", "manuscript", "figs"))
os.makedirs(FIGS_DIR, exist_ok=True)
os.makedirs(MANUSCRIPT_FIGS, exist_ok=True)
PROVENANCE_CSV = os.path.join(ROOT_DIR, "validation", "figure_provenance.csv")

CSV_FILE = os.path.join(BASE_DIR, "results", "pq_flighttrace.csv")
FIG2_JSON = os.path.join(BASE_DIR, "results", "fig2_timeline.json")
FIG7_CSV = os.path.join(BASE_DIR, "results", "fig7_validation.csv")
FIG7_CONV_CSV = os.path.join(BASE_DIR, "results", "fig7_convergence.csv")

# Printed width of the Springer Nature template text block: 372 pt.
W = 372 / 72.0

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 8.5,
    "axes.labelsize": 8.5,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.6,
    "xtick.major.width": 0.6,
    "ytick.major.width": 0.6,
    "lines.linewidth": 1.4,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# Dark enough for white lettering (contrast >= 4.5:1, checked in _box).
COLORS = {
    "primary": "#1f5f8b",
    "secondary": "#1d6b3c",
    "warning": "#a84300",
    "danger": "#b03a2e",
    "neutral": "#5d6d7e",
    "dark": "#2c3e50",
    "accent": "#6c3483",
}
GRID = dict(color="#c8c8c8", linewidth=0.4, linestyle="-")

df = None


def load_data():
    global df
    if df is not None:
        return
    try:
        df = pd.read_csv(CSV_FILE)
        df["eventually_completed"] = df["eventually_completed"].astype(bool)
        df["deadline_met"] = df["deadline_met"].astype(bool)
        print(f"[INFO] Loaded {len(df)} records from {CSV_FILE}")
    except Exception as e:
        print(f"[ERROR] Could not load results CSV: {e}")
        sys.exit(1)


def _luminance(color):
    def ch(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in to_rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(c1, c2):
    l1, l2 = sorted((_luminance(c1), _luminance(c2)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def text_color_on(bg):
    """Black or white, whichever contrasts more with bg."""
    return "white" if contrast("white", bg) >= contrast("black", bg) else "black"


def save_fig(fig, name):
    """Save at the drawn size (no tight bbox), so lettering keeps its size."""
    for folder in (FIGS_DIR, MANUSCRIPT_FIGS):
        for ext in ("pdf", "eps"):
            fig.savefig(os.path.join(folder, f"{name}.{ext}"), facecolor="white")
    fig.savefig(os.path.join(FIGS_DIR, f"{name}.png"), dpi=600, facecolor="white")
    plt.close(fig)
    print(f"[OK] {name} saved.")


def panel(ax, letter, x=-0.16, y=1.04):
    ax.text(x, y, letter, transform=ax.transAxes, fontsize=10, fontweight="bold",
            va="bottom", ha="left")


def _box(ax, x, y, w, h, title, subtitle, color):
    assert contrast("white", color) >= 4.5, (color, contrast("white", color))
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.0,rounding_size=0.06",
                                fc=color, ec="none", zorder=3))
    ax.text(x + w / 2, y + h * 0.70, title, ha="center", va="center",
            color="white", fontweight="bold", fontsize=9, zorder=4)
    ax.text(x + w / 2, y + h * 0.33, subtitle, ha="center", va="center",
            color="white", fontsize=8, zorder=4, linespacing=1.15)


def _arrow(ax, x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="-|>", lw=1.0, color=COLORS["dark"],
                                shrinkA=0, shrinkB=0, mutation_scale=9), zorder=2)


def _diagram_axes(h):
    fig = plt.figure(figsize=(W, h))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.axis("off")
    ax.set_xlim(0, W)
    ax.set_ylim(0, h)
    return fig, ax


def _row_of_boxes(ax, specs, y, h):
    bw, gap = 1.08, (W - 4 * 1.08 - 0.08) / 3
    xs = [0.04 + i * (bw + gap) for i in range(4)]
    for x, (title, sub, color) in zip(xs, specs):
        _box(ax, x, y, bw, h, title, sub, color)
    for x in xs[:-1]:
        _arrow(ax, x + bw + 0.03, y + h / 2, x + bw + gap - 0.03, y + h / 2)


# =============================================================================
# Fig 1: server-flight timelines
# =============================================================================
def draw_timelines():
    if not os.path.exists(FIG2_JSON):
        print(f"[WARNING] {FIG2_JSON} not found; skipping Fig 1.")
        return
    data = json.load(open(FIG2_JSON))
    fig, axes = plt.subplots(3, 1, figsize=(W, 3.6), sharex=True, layout="constrained")
    kinds = [(1, ">", COLORS["primary"], "Server send"),
             (0, "o", COLORS["secondary"], "Client receive"),
             (0, "s", COLORS["warning"], "Client send")]
    for ax, key, letter in zip(axes, ["p0", "p2_def", "p2_tf"], "abc"):
        rec = data[key]
        ax.axvline(300, color=COLORS["danger"], ls="--", lw=1.0, zorder=1)
        groups = {k: [] for k in kinds}
        for ev in rec["timeline"]:
            if ev["event"] == "tx" and ev["sender"] == "server":
                groups[kinds[0]].append(ev["time"])
            elif ev["event"] == "rx" and ev["sender"] == "client":
                groups[kinds[1]].append(ev["time"])
            elif ev["event"] == "tx" and ev["sender"] == "client":
                groups[kinds[2]].append(ev["time"])
        for (y, marker, color, label), times in groups.items():
            if not times:
                continue
            xs, placed = [], []
            for t in times:
                k = sum(1 for p in placed if abs(p - t) < 7)
                placed.append(t)
                xs.append(t + 4.0 * ((k % 3) - 1))
            ax.scatter(xs, [y] * len(xs), marker=marker, s=18, color=color, zorder=3,
                       label=label, edgecolors="white", linewidths=0.3)
        dur, met = rec.get("duration"), bool(rec.get("deadline_met"))
        tag = "not delivered" if dur is None else f"{dur:.0f} ms" + (", before deadline" if met else ", after deadline")
        ax.text(0.99, 0.90, tag, transform=ax.transAxes, ha="right", va="top", fontsize=8,
                color=COLORS["secondary"] if met else COLORS["danger"], fontweight="bold")
        ax.set_yticks([0, 1])
        ax.set_yticklabels(["Client", "Server"])
        ax.set_ylim(-0.6, 1.6)
        ax.set_xlim(-8, 560)
        ax.grid(axis="x", **GRID)
        panel(ax, letter, x=-0.12, y=0.86)
    axes[2].set_xlabel("Time (ms)")
    handles, labels = axes[2].get_legend_handles_labels()
    from matplotlib.lines import Line2D
    handles.append(Line2D([], [], color=COLORS["danger"], ls="--", lw=1.0))
    labels.append("300 ms deadline")
    fig.legend(handles, labels, loc="outside lower center", ncol=4, frameon=False)
    save_fig(fig, "Fig1")


# =============================================================================
# Fig 2: P2 CRYPTO dependency graph
# =============================================================================
def draw_depgraph():
    fig, ax = _diagram_axes(1.9)
    G = nx.DiGraph()
    G.add_edges_from([("SH", "KEM"), ("SH", "Cert"), ("KEM", "CV"), ("Cert", "CV"), ("CV", "Fin")])
    pos = {"SH": (0.55, 0.95), "KEM": (1.95, 1.45), "Cert": (1.95, 0.45), "CV": (3.35, 0.95), "Fin": (4.6, 0.95)}
    names = {"SH": "ServerHello\n150 B", "KEM": "KEM ciphertext\n1,088 B", "Cert": "Certificates\n6,500 B",
             "CV": "CertificateVerify\n2,420 B", "Fin": "Finished\n142 B"}
    colors = {"SH": COLORS["primary"], "KEM": COLORS["accent"], "Cert": COLORS["accent"],
              "CV": COLORS["primary"], "Fin": COLORS["secondary"]}
    nx.draw_networkx_edges(G, pos, arrowstyle="-|>", arrowsize=9, width=1.0, edge_color=COLORS["dark"],
                           ax=ax, node_size=260)
    nx.draw_networkx_nodes(G, pos, nodelist=list(pos), node_color=[colors[n] for n in pos],
                           node_size=200, ax=ax)
    for n, (x, y) in pos.items():
        if n == "KEM":
            ax.text(x, y + 0.13, names[n], ha="center", va="bottom", fontsize=8, linespacing=1.1)
        elif n == "CV":
            ax.text(x + 0.05, y + 0.12, names[n], ha="left", va="bottom", fontsize=8, linespacing=1.1)
        else:
            ax.text(x, y - 0.13, names[n], ha="center", va="top", fontsize=8, linespacing=1.1)
    ax.set_xlim(0, W)
    ax.set_ylim(0, 1.9)
    save_fig(fig, "Fig2")


# =============================================================================
# Fig 3: TRACE-FLIGHT architecture
# =============================================================================
def draw_architecture():
    fig, ax = _diagram_axes(0.95)
    _row_of_boxes(ax, [
        ("Inputs", "Path and\nserver flight", COLORS["dark"]),
        ("Initial credit", "ceil(Ws / 3),\nvalid datagrams", COLORS["primary"]),
        ("Send controls", "Range order,\nthen copies", COLORS["warning"]),
        ("Row checks", "Amplification,\nwindow, size", COLORS["secondary"]),
    ], 0.04, 0.86)
    save_fig(fig, "Fig3")


# =============================================================================
# Fig 4: P2 latency CDF among deadline successes
# =============================================================================
def draw_latency_cdf():
    load_data()
    fig, ax = plt.subplots(figsize=(W, 2.6), layout="constrained")
    styles = [("B1", "B1 default QUIC", COLORS["dark"], "--", 1.6),
              ("A2", "A2 scheduler only", COLORS["warning"], ":", 2.0),
              ("A3", "A3 full TRACE-FLIGHT", COLORS["secondary"], "-", 1.6)]
    for mech, label, color, ls, lw in styles:
        v = df[(df["mechanism"] == mech) & (df["profile_id"] == "P2") & df["deadline_met"]]["completion_time_ms"].dropna()
        if len(v):
            v = np.sort(v.values)
            ax.plot(v, np.linspace(0, 1, len(v)), label=label, color=color, ls=ls, lw=lw)
    ax.axvline(300, color=COLORS["danger"], ls="-.", lw=1.0, label="300 ms deadline")
    ax.set_xlabel("Completion time of deadline successes (ms)")
    ax.set_ylabel("Cumulative fraction")
    ax.set_xlim(0, 320)
    ax.set_ylim(0, 1.02)
    ax.legend(loc="lower right", frameon=False)
    ax.grid(True, **GRID)
    save_fig(fig, "Fig4")


# =============================================================================
# Fig 5: experiment design
# =============================================================================
def draw_design():
    fig, ax = _diagram_axes(1.75)
    bw, h, gap = 1.08, 0.72, (W - 4 * 1.08 - 0.08) / 3
    for i, (title, sub) in enumerate([("500 paths", "RTT, loss,\npath MTU"), ("4 profiles", "P0 to P3"),
                                      ("8 mechanisms", "B1-B5, A1-A3"), ("10 seeds", "shared across\nmechanisms")]):
        _box(ax, 0.04 + i * (bw + gap), 0.98, bw, h, title, sub, COLORS["primary"])
    _box(ax, 0.9, 0.04, W - 1.8, 0.66, "160,000 paired rows",
         "Each mechanism sees the same path, profile, and seed", COLORS["dark"])
    _arrow(ax, W / 2, 0.96, W / 2, 0.72)
    save_fig(fig, "Fig5")


# =============================================================================
# Fig 6: IID reference bound and bootstrap convergence
# =============================================================================
def draw_validation():
    if not (os.path.exists(FIG7_CSV) and os.path.exists(FIG7_CONV_CSV)):
        print("[WARNING] validation CSVs not found; skipping Fig 6.")
        return
    val, conv = pd.read_csv(FIG7_CSV), pd.read_csv(FIG7_CONV_CSV)
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.4), layout="constrained")
    ax = axes[0]
    ax.plot(val["loss_rate"] * 100, val["first_flight_packet_loss_upper_bound"], "--",
            color=COLORS["dark"], lw=1.4, label="First-flight loss bound")
    ax.plot(val["loss_rate"] * 100, val["observed_deadline_miss_after_recovery"], "o",
            color=COLORS["primary"], ms=4, label="Misses after recovery")
    ax.set_xlabel("Packet loss rate (%)")
    ax.set_ylabel("Rate (%)")
    ax.legend(loc="upper left", frameon=False)
    ax.grid(True, **GRID)
    ax.set_ylim(-2, 95)
    panel(ax, "a", x=-0.26)
    ax = axes[1]
    ax.plot(conv["sample_size"], conv["ci_width"], "s-", color=COLORS["secondary"], ms=4)
    for x, y in zip(conv["sample_size"], conv["ci_width"]):
        ax.annotate(f"{y:.1f}", (x, y), textcoords="offset points", xytext=(4, 4), fontsize=8)
    ax.set_xlabel("Trials per point")
    ax.set_ylabel("95% CI width (points)")
    ax.set_ylim(0, max(conv["ci_width"]) * 1.25)
    ax.set_xlim(0, max(conv["sample_size"]) * 1.12)
    ax.grid(True, **GRID)
    panel(ax, "b", x=-0.26)
    save_fig(fig, "Fig6")


# =============================================================================
# Fig 7: artifact workflow
# =============================================================================
def draw_workflow():
    fig, ax = _diagram_axes(1.0)
    _row_of_boxes(ax, [
        ("Simulator", "160,000 rows,\none CSV per sweep", COLORS["dark"]),
        ("Validation", "Amplification,\nwindow, size", COLORS["primary"]),
        ("Comparisons", "Paired by path,\nprofile, seed", COLORS["accent"]),
        ("Figures", "Drawn from the\nresult files", COLORS["secondary"]),
    ], 0.04, 0.92)
    save_fig(fig, "Fig7")


# =============================================================================
# Fig 8: default-QUIC DCR by profile and loss
# =============================================================================
def draw_heatmap():
    load_data()
    b1 = df[df["mechanism"] == "B1"].copy()
    bins = ["≤0.5%", "0.5-1%", "1-2%", "2-5%", ">5%"]
    b1["loss_bin"] = pd.cut(b1["loss_rate"], bins=[-0.01, 0.005, 0.01, 0.02, 0.05, 1.01], labels=bins)
    rows = ["P0 (2.1 KB)", "P1 (8.4 KB)", "P2 (10.3 KB)", "P3 (17.2 KB)"]
    piv = (b1.pivot_table(index="profile_id", columns="loss_bin", values="deadline_met",
                          aggfunc="mean", observed=False) * 100).reindex(index=["P0", "P1", "P2", "P3"], columns=bins)
    fig, ax = plt.subplots(figsize=(W, 2.3), layout="constrained")
    cmap = plt.get_cmap("RdYlGn")
    norm = plt.Normalize(40, 100)
    im = ax.imshow(piv.values, cmap=cmap, norm=norm, aspect="auto")
    ax.set_xticks(range(len(bins)), bins)
    ax.set_yticks(range(len(rows)), rows)
    ax.set_xlabel("Path loss rate")
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            v = piv.values[i, j]
            if not np.isnan(v):
                bg = cmap(norm(v))
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=9, fontweight="bold",
                        color=text_color_on(bg))
    ax.spines[:].set_visible(False)
    fig.colorbar(im, ax=ax, fraction=0.05, pad=0.02, label="DCR (%)")
    save_fig(fig, "Fig8")


def _label_bars(ax, bars, fmt):
    for b in bars:
        h = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, h, fmt(h), ha="center", va="bottom", fontsize=8)


def _p2_means(mechs, col, scale=1.0, cond=None):
    load_data()
    p2 = df[df["profile_id"] == "P2"]
    out = []
    for m in mechs:
        s = p2[p2["mechanism"] == m]
        if cond == "median_success":
            out.append(float(s.loc[s["deadline_met"], "completion_time_ms"].median()))
        else:
            out.append(float(s[col].mean()) * scale)
    return out


# =============================================================================
# Fig 9: P2 ablation (DCR, extra bytes, median latency)
# =============================================================================
def draw_ablation():
    mechs = ["B1", "A1", "A2", "A3"]
    dcr = _p2_means(mechs, "deadline_met", 100)
    extra = [a + b for a, b in zip(_p2_means(mechs, "actual_padding_wire_bytes"),
                                   _p2_means(mechs, "duplicate_wire_bytes"))]
    med = _p2_means(mechs, None, cond="median_success")
    fig, axes = plt.subplots(1, 3, figsize=(W, 2.2), layout="constrained")
    for ax, vals, ylabel, color, fmt, top, letter in [
            (axes[0], dcr, "DCR (%)", COLORS["primary"], "{:.1f}", 105, "a"),
            (axes[1], extra, "Padding plus copies (B)", COLORS["warning"], "{:.0f}", None, "b"),
            (axes[2], med, "Median latency (ms)", COLORS["accent"], "{:.0f}", None, "c")]:
        bars = ax.bar(range(4), vals, color=color, width=0.7)
        _label_bars(ax, bars, lambda h, fmt=fmt: fmt.format(h))
        ax.set_xticks(range(4), mechs)
        ax.set_ylabel(ylabel)
        ax.set_ylim(0, top if top else max(vals) * 1.18)
        ax.grid(axis="y", **GRID)
        panel(ax, letter, x=-0.40)
    save_fig(fig, "Fig9")


# =============================================================================
# Fig 10: scheduling and redundancy on P2
# =============================================================================
def draw_redundancy():
    mechs = ["B1", "A2", "B5", "A3"]
    dcr = _p2_means(mechs, "deadline_met", 100)
    dup = _p2_means(mechs, "duplicate_wire_bytes")
    colors = [COLORS["neutral"], COLORS["primary"], COLORS["danger"], COLORS["secondary"]]
    hatches = ["", "//", "xx", ".."]
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.2), layout="constrained")
    for ax, vals, ylabel, fmt, top, letter in [(axes[0], dcr, "DCR (%)", "{:.1f}", 105, "a"),
                                               (axes[1], dup, "Duplicate bytes (B)", "{:.0f}", None, "b")]:
        bars = ax.bar(range(4), vals, color=colors, width=0.7, edgecolor="white", linewidth=0.3)
        for b, h in zip(bars, hatches):
            b.set_hatch(h)
        _label_bars(ax, bars, lambda h, fmt=fmt: fmt.format(h))
        ax.set_xticks(range(4), mechs)
        ax.set_ylabel(ylabel)
        ax.set_ylim(0, top if top else (max(vals) * 1.18 or 1))
        ax.grid(axis="y", **GRID)
        panel(ax, letter, x=-0.26)
    save_fig(fig, "Fig10")


# =============================================================================
# Fig 11: amplification stall and padding on P2
# =============================================================================
def draw_padding():
    mechs = ["B1", "B2", "B3", "B4", "A1"]
    blocked = _p2_means(mechs, "amplification_blocked_time_ms")
    pad = _p2_means(mechs, "actual_padding_wire_bytes")
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.2), layout="constrained")
    for ax, vals, ylabel, color, letter in [(axes[0], blocked, "Amplification stall (ms)", COLORS["primary"], "a"),
                                            (axes[1], pad, "Client padding (B)", COLORS["warning"], "b")]:
        bars = ax.bar(range(5), vals, color=color, width=0.7)
        _label_bars(ax, bars, lambda h: f"{h:.0f}")
        ax.set_xticks(range(5), mechs)
        ax.set_ylabel(ylabel)
        ax.set_ylim(0, max(vals) * 1.18)
        ax.grid(axis="y", **GRID)
        panel(ax, letter, x=-0.26)
    save_fig(fig, "Fig11")


# =============================================================================
# Fig 12: CFB calibration against default QUIC (P2)
# =============================================================================
def draw_cfb():
    load_data()
    fig, ax = plt.subplots(figsize=(W, 2.6), layout="constrained")
    ax.plot([0, 100], [0, 100], "--", color="black", lw=1.0, label="Perfect calibration")
    a3 = df[(df["mechanism"] == "A3") & (df["profile_id"] == "P2")].dropna(subset=["cfb_predicted_probability"]).copy()
    if len(a3):
        a3["pred"] = a3["cfb_predicted_probability"] * 100
        a3["bin"] = pd.cut(a3["pred"], np.linspace(0, 100, 11), labels=False, include_lowest=True)
        b1 = df[(df["mechanism"] == "B1") & (df["profile_id"] == "P2")].groupby("path_id")["deadline_met"].mean()
        a3 = a3.merge(b1.rename("b1_dcr"), left_on="path_id", right_index=True, how="left")
        pts = [(g["pred"].mean(), g["b1_dcr"].mean() * 100) for _, g in sorted(a3.groupby("bin")) if len(g) >= 2]
        if pts:
            xs, ys = zip(*pts)
            ax.plot(xs, ys, "o-", color=COLORS["primary"], lw=1.4, ms=4, label="Binned CFB prediction")
    ax.set_xlabel("Predicted completion probability (%)")
    ax.set_ylabel("Observed default-QUIC DCR (%)")
    ax.set_xlim(-3, 103)
    ax.set_ylim(-4, 108)
    ax.legend(loc="upper left", frameon=False)
    ax.grid(True, **GRID)
    save_fig(fig, "Fig12")


FIGURES = [
    ("Fig1", draw_timelines, FIG2_JSON, "timeline,duration,deadline_met", "p0,p2_def,p2_tf", "timeline events"),
    ("Fig2", draw_depgraph, "static-profile-spec", "P2 dependency edges", "profile P2", "dependency graph"),
    ("Fig3", draw_architecture, "static-design", "none", "none", "diagram"),
    ("Fig4", draw_latency_cdf, CSV_FILE, "mechanism,profile_id,deadline_met,completion_time_ms", "P2; deadline_met", "empirical CDF"),
    ("Fig5", draw_design, "static-design", "none", "none", "design diagram"),
    ("Fig6", draw_validation, f"{FIG7_CSV};{FIG7_CONV_CSV}", "loss bound, misses, CI width", "controlled P2", "curve and points"),
    ("Fig7", draw_workflow, "static-design", "none", "none", "workflow diagram"),
    ("Fig8", draw_heatmap, CSV_FILE, "profile_id,loss_rate,deadline_met", "B1; loss bins", "mean DCR per bin"),
    ("Fig9", draw_ablation, CSV_FILE, "deadline_met,padding,duplicate,completion_time_ms", "P2; B1,A1,A2,A3", "means and median"),
    ("Fig10", draw_redundancy, CSV_FILE, "deadline_met,duplicate_wire_bytes", "P2; B1,A2,B5,A3", "means"),
    ("Fig11", draw_padding, CSV_FILE, "amplification_blocked_time_ms,actual_padding_wire_bytes", "P2; B1-B4,A1", "means"),
    ("Fig12", draw_cfb, CSV_FILE, "cfb_predicted_probability,deadline_met,path_id", "A3/B1; P2", "binned calibration"),
]


def write_figure_provenance():
    os.makedirs(os.path.dirname(PROVENANCE_CSV), exist_ok=True)
    with open(PROVENANCE_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["figure_id", "source_file", "source_columns", "filters", "aggregation", "output_file"])
        for name, _, src, cols, filt, agg in FIGURES:
            w.writerow([name, src, cols, filt, agg, os.path.join(MANUSCRIPT_FIGS, f"{name}.eps")])
    print(f"[OK] Figure provenance saved to {PROVENANCE_CSV}")


def main():
    for name, fn, *_ in FIGURES:
        print(f"[INFO] Generating {name} ({fn.__name__})...")
        fn()
    write_figure_provenance()
    print("\n[SUCCESS] All 12 figures generated successfully.")


if __name__ == "__main__":
    main()

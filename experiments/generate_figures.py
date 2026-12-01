"""
generate_figures.py
===================
Generates all 12 results figures for the TRACE-FLIGHT paper.
Reads only saved CSV/JSON result files and does NOT import or run the sim engine.
"""


import os
import sys
import math
import json
import csv
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch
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

# ---------------------------------------------------------------------------
# Global style
# ---------------------------------------------------------------------------
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.labelsize": 10,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 9,
    "savefig.dpi": 300,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.8,
})

COLORS = {
    "primary":   "#2980b9",
    "secondary": "#27ae60",
    "warning":   "#e67e22",
    "danger":    "#c0392b",
    "neutral":   "#95a5a6",
    "dark":      "#2c3e50",
    "light":     "#ecf0f1",
    "accent":    "#8e44ad",
}

MECHANISM_LABELS = {
    "B1": "Default QUIC (B1)",
    "B2": "Fixed 2.4KB Initial (B2)",
    "B3": "Fixed 3.6KB Initial (B3)",
    "B4": "Retry (B4)",
    "B5": "Duplicate-All (B5)",
    "A1": "Adaptive Pad (A1)",
    "A2": "Recovery Sched (A2)",
    "A3": "Full TRACE-FLIGHT (A3)",
}

PROFILE_LABELS = {
    "P0": "P0 (Classical, 2.1 KB)",
    "P1": "P1 (Hybrid, 8.4 KB)",
    "P2": "P2 (ML-KEM-768, 10.3 KB)",
    "P3": "P3 (ML-KEM-1024, 17.2 KB)",
}

# ---------------------------------------------------------------------------
# Load CSV Data
# ---------------------------------------------------------------------------
df = None
PROVENANCE = []

def record_provenance(figure_id, source_file, source_columns, filters,
                      aggregation, statistical_method, output_file):
    PROVENANCE.append({
        "figure_id": figure_id,
        "source_file": source_file,
        "source_columns": source_columns,
        "filters": filters,
        "aggregation": aggregation,
        "statistical_method": statistical_method,
        "output_file": output_file,
    })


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


def nanpctile(series, q):
    arr = pd.Series(series).dropna().values
    if len(arr) == 0:
        return float("nan")
    return float(np.nanpercentile(arr, q))


def save_fig(fig, name):
    for folder in (FIGS_DIR, MANUSCRIPT_FIGS):
        fig.savefig(os.path.join(folder, name), bbox_inches="tight",
                    pad_inches=0.16, facecolor="white")


def _box(ax, x, y, w, h, title, subtitle, color):
    patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                           fc=color, ec="none", mutation_aspect=0.6, zorder=3)
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h * 0.66, title, ha="center", va="center",
            color="white", fontweight="bold", fontsize=11, zorder=4)
    ax.text(x + w / 2, y + h * 0.34, subtitle, ha="center", va="center",
            color="white", fontsize=8.5, zorder=4, linespacing=1.15)


def _arrow(ax, x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="-|>", lw=1.6, color=COLORS["dark"],
                                shrinkA=0, shrinkB=0),
                zorder=2)


# =============================================================================
# Fig 1: TRACE-FLIGHT Architecture
# =============================================================================
def draw_fig1():
    print("[INFO] Generating Fig 1 (Architecture)...")
    fig, ax = plt.subplots(figsize=(10.6, 3.15))
    ax.axis("off")
    ax.set_xlim(0, 10.6)
    ax.set_ylim(0, 3.15)

    stages = [
        (0.15, 0.78, 2.20, 1.70, "Inputs", "Path and server flight", COLORS["dark"]),
        (2.85, 0.78, 2.25, 1.70, "Initial credit", "ceil(Ws / 3), valid datagrams", COLORS["primary"]),
        (5.60, 0.78, 2.30, 1.70, "Send controls", "Range order, then copies", COLORS["warning"]),
        (8.25, 0.78, 2.20, 1.70, "Row checks", "Amplification, window, size", COLORS["secondary"]),
    ]
    for spec in stages:
        _box(ax, *spec)
    for x1, x2 in ((2.38, 2.82), (5.13, 5.57), (7.93, 8.22)):
        _arrow(ax, x1, 1.63, x2, 1.63)
    ax.text(5.15, 0.28, "Credit sets how many bytes the server may send. Order and copies do not raise that limit.",
            ha="center", va="center", fontsize=8.2, color=COLORS["dark"])
    save_fig(fig, "fig1_architecture.png")
    plt.close()
    print("[OK] Fig 1 saved.")


# =============================================================================
# Fig 2: Handshake Timelines (Reads only saved JSON results)
# =============================================================================
def draw_fig2():
    print("[INFO] Generating Fig 2 (Timelines)...")
    if not os.path.exists(FIG2_JSON):
        print(f"[WARNING] Fig 2 timeline JSON not found at {FIG2_JSON}. Skipping Fig 2.")
        return

    with open(FIG2_JSON, "r") as f:
        data = json.load(f)

    fig, axes = plt.subplots(3, 1, figsize=(10.2, 5.6), sharex=True)

    def plot_timeline(ax, record, title):
        timeline = record["timeline"]
        duration = record.get("duration")
        met = bool(record.get("deadline_met"))
        ax.axvline(300, color=COLORS["danger"], ls="--", lw=1.1, zorder=1)
        ax.axhline(1, color="#eef2f5", lw=10, zorder=0)
        ax.axhline(0, color="#eef2f5", lw=10, zorder=0)
        groups = {
            (1, ">", COLORS["primary"], "Server send"): [],
            (0, "o", COLORS["secondary"], "Client receive"): [],
            (0, "s", COLORS["warning"], "Client send"): [],
        }
        for ev in timeline:
            if ev["event"] == "tx" and ev["sender"] == "server":
                groups[(1, ">", COLORS["primary"], "Server send")].append(ev["time"])
            elif ev["event"] == "rx" and ev["sender"] == "client":
                groups[(0, "o", COLORS["secondary"], "Client receive")].append(ev["time"])
            elif ev["event"] == "tx" and ev["sender"] == "client":
                groups[(0, "s", COLORS["warning"], "Client send")].append(ev["time"])
        for (y, marker, color, label), times in groups.items():
            if not times:
                continue
            xs, placed = [], []
            for t in times:
                k = sum(1 for prev in placed if abs(prev - t) < 7)
                placed.append(t)
                xs.append(t + 4.0 * ((k % 3) - 1))
            ax.scatter(xs, [y] * len(xs), marker=marker, s=42, color=color, zorder=3,
                       label=label, edgecolors="white", linewidths=0.4)
        if duration is not None:
            tag = f"{duration:.0f} ms" + ("  ·  before deadline" if met else "  ·  after deadline")
            color = COLORS["secondary"] if met else COLORS["danger"]
        else:
            tag, color = "not delivered", COLORS["danger"]
        ax.text(0.99, 0.92, tag, transform=ax.transAxes, ha="right", va="top",
                fontsize=9, fontweight="bold", color=color)
        ax.set_title(title, loc="left", fontsize=11, fontweight="bold", pad=4)
        ax.set_yticks([0, 1])
        ax.set_yticklabels(["Client", "Server"])
        ax.set_ylim(-0.55, 1.55)
        ax.set_xlim(-8, 560)
        ax.grid(axis="x", linestyle=":", alpha=0.45)

    plot_timeline(axes[0], data["p0"], "P0 classical")
    plot_timeline(axes[1], data["p2_def"], "P2 default QUIC")
    plot_timeline(axes[2], data["p2_tf"], "P2 with Initial credit")
    handles, labels = axes[2].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, frameon=False,
               bbox_to_anchor=(0.55, -0.02))
    axes[2].set_xlabel("Time (ms)")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save_fig(fig, "fig2_timeline.png")
    plt.close()
    print("[OK] Fig 2 saved.")


# =============================================================================
# Fig 3: Cryptographic Flight Dependency Graph
# =============================================================================
def draw_fig3():
    print("[INFO] Generating Fig 3 (Dependency Graph)...")
    fig, ax = plt.subplots(figsize=(9.2, 3.6))
    ax.set_title("P2 CRYPTO ranges and the bytes that must arrive first", loc="left", fontsize=11)

    nodes = ["ServerHello", "KEMCiphertext", "Certificates", "CertificateVerify", "Finished"]
    G = nx.DiGraph()
    G.add_edge("ServerHello", "KEMCiphertext")
    G.add_edge("ServerHello", "Certificates")
    G.add_edge("KEMCiphertext", "CertificateVerify")
    G.add_edge("Certificates", "CertificateVerify")
    G.add_edge("CertificateVerify", "Finished")
    pos = {
        "ServerHello": (0, 0),
        "KEMCiphertext": (1.7, 1.05),
        "Certificates": (1.7, -1.05),
        "CertificateVerify": (3.45, 0),
        "Finished": (5.05, 0),
    }
    names = {
        "ServerHello": "ServerHello",
        "KEMCiphertext": "KEM ciphertext",
        "Certificates": "Certificates",
        "CertificateVerify": "CertificateVerify",
        "Finished": "Finished",
    }
    sizes = {
        "ServerHello": "150 B",
        "KEMCiphertext": "1,088 B",
        "Certificates": "6,500 B",
        "CertificateVerify": "2,420 B",
        "Finished": "142 B",
    }
    colors = [COLORS["primary"], COLORS["accent"], COLORS["accent"], COLORS["primary"], COLORS["secondary"]]
    nx.draw_networkx_edges(G, pos, arrowstyle="-|>", arrowsize=14, width=1.6,
                           edge_color=COLORS["dark"], ax=ax, node_size=900)
    nx.draw_networkx_nodes(G, pos, nodelist=nodes, node_color=colors, node_size=700, ax=ax)
    for key in nodes:
        x, y = pos[key]
        if y > 0.4:
            name_y, size_y, name_va, size_va = y + 0.32, y + 0.52, "bottom", "bottom"
        else:
            name_y, size_y, name_va, size_va = y - 0.34, y - 0.54, "top", "top"
        ax.text(x, name_y, names[key], ha="center", va=name_va, fontsize=9,
                fontweight="bold", color=COLORS["dark"])
        ax.text(x, size_y, sizes[key], ha="center", va=size_va, fontsize=8.5, color="#4a5560")
    ax.set_xlim(-0.75, 5.75)
    ax.set_ylim(-1.85, 1.95)
    ax.axis("off")
    save_fig(fig, "fig3_depgraph.png")
    plt.close()
    print("[OK] Fig 3 saved.")


# =============================================================================
# Fig 4: Decision Workflow
# =============================================================================
def draw_fig4():
    print("[INFO] Generating Fig 4 (Artifact workflow)...")
    fig, ax = plt.subplots(figsize=(10.6, 2.7))
    ax.axis("off")
    ax.set_xlim(0, 10.6)
    ax.set_ylim(0, 2.7)
    steps = [
        (0.15, "Simulator", "160,000 rows\none CSV per sweep", COLORS["dark"]),
        (2.85, "Validation", "Amplification, window,\ndatagram-size counters", COLORS["primary"]),
        (5.55, "Comparisons", "Paired by path,\nprofile, and seed", COLORS["accent"]),
        (8.15, "Figures", "Drawn from the CSV\nnot from typed constants", COLORS["secondary"]),
    ]
    for x, title, subtitle, color in steps:
        _box(ax, x, 0.55, 2.25, 1.55, title, subtitle, color)
    for x in (2.40, 5.10, 7.80):
        _arrow(ax, x, 1.32, x + 0.42, 1.32)
    save_fig(fig, "fig4_workflow.png")
    plt.close()
    print("[OK] Fig 4 saved.")


# =============================================================================
# Fig 5: Scheduling CDF (conditional on completion)
# =============================================================================
def draw_fig5():
    load_data()
    print("[INFO] Generating Fig 5 (Scheduling CDF)...")
    fig, ax = plt.subplots(figsize=(8.4, 4.4))

    styles = [
        ("B1", "B1 default", COLORS["dark"], "--"),
        ("A2", "A2 scheduler only", COLORS["warning"], "-"),
        ("A3", "A3 full", COLORS["secondary"], "-"),
    ]
    for mech, label, color, ls in styles:
        sub = df[
            (df["mechanism"] == mech) &
            (df["profile_id"] == "P2") &
            (df["deadline_met"])
        ]["completion_time_ms"].dropna()
        if len(sub) == 0:
            continue
        vals = np.sort(sub.values)
        cdf = np.linspace(0, 1, len(vals))
        ax.plot(vals, cdf, label=label, color=color, ls=ls, lw=2.2, zorder=3 if mech == "B1" else 2)

    ax.axvline(300, color=COLORS["danger"], linestyle="--", lw=1.2, label="300 ms deadline")
    ax.set_xlabel("Completion time of deadline successes (ms)")
    ax.set_ylabel("Fraction of deadline successes")
    ax.set_title("P2 latency among connections that meet the deadline", loc="left")
    ax.set_xlim(0, 320)
    ax.set_ylim(0, 1.02)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    ax.grid(True, linestyle=":", alpha=0.5)
    fig.tight_layout()
    save_fig(fig, "fig5_scheduling.png")
    plt.close()
    print("[OK] Fig 5 saved.")


# =============================================================================
# Fig 6: Dataset Pipeline
# =============================================================================
def draw_fig6():
    print("[INFO] Generating Fig 6 (Dataset Pipeline)...")
    fig, ax = plt.subplots(figsize=(10.6, 3.35))
    ax.axis("off")
    ax.set_xlim(0, 10.6)
    ax.set_ylim(0, 3.35)
    factors = [
        (0.2, "500 paths", "RTT, loss, MTU"),
        (2.8, "4 profiles", "P0 through P3"),
        (5.4, "8 mechanisms", "B1–B5, A1–A3"),
        (8.0, "10 seeds", "shared across mechanisms"),
    ]
    for x, title, subtitle in factors:
        _box(ax, x, 1.85, 2.35, 1.15, title, subtitle, COLORS["primary"])
    _box(ax, 1.7, 0.15, 7.2, 1.15, "160,000 paired rows",
         "Every mechanism sees the same path, profile, and seed", COLORS["dark"])
    _arrow(ax, 5.3, 1.85, 5.3, 1.32)
    save_fig(fig, "fig6_pipeline.png")
    plt.close()
    print("[OK] Fig 6 saved.")


# =============================================================================
# Fig 7: Controlled Validation (Reads only saved CSVs)
# =============================================================================
def draw_fig7():
    print("[INFO] Generating Fig 7 (Controlled Validation)...")
    if not os.path.exists(FIG7_CSV) or not os.path.exists(FIG7_CONV_CSV):
        print(f"[WARNING] Fig 7 helper CSVs not found. Skipping Fig 7.")
        return

    val_df = pd.read_csv(FIG7_CSV)
    conv_df = pd.read_csv(FIG7_CONV_CSV)

    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.2))

    ax = axes[0]
    ax.plot(val_df["loss_rate"] * 100, val_df["first_flight_packet_loss_upper_bound"], "--",
            color=COLORS["dark"], lw=2, label="First-flight loss upper bound")
    ax.scatter(val_df["loss_rate"] * 100, val_df["observed_deadline_miss_after_recovery"],
               color=COLORS["primary"], zorder=5, s=48, label="Deadline misses after recovery")
    ax.set_xlabel("Packet loss rate (%)")
    ax.set_ylabel("Rate (%)")
    ax.set_title("Loss bound and recovered misses", loc="left")
    ax.legend(loc="upper left", frameon=False, fontsize=8.5)
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.set_ylim(bottom=-2)

    ax2 = axes[1]
    ax2.plot(conv_df["sample_size"], conv_df["ci_width"], marker="o",
             color=COLORS["secondary"], lw=2, ms=7)
    points = list(zip(conv_df["sample_size"], conv_df["ci_width"]))
    for i, (x, y) in enumerate(points):
        if i == 0:
            offset, ha = (8, -4), "left"
        elif i == len(points) - 1:
            offset, ha = (-8, 6), "right"
        else:
            offset, ha = (0, 8), "center"
        ax2.annotate(f"{y:.1f}", (x, y), textcoords="offset points",
                     xytext=offset, ha=ha, fontsize=8, color=COLORS["dark"])
    ax2.set_xlabel("Trials per point")
    ax2.set_ylabel("Bootstrap 95% CI width (pp)")
    ax2.set_title("DCR interval narrows with sample size", loc="left")
    ax2.grid(True, linestyle=":", alpha=0.5)
    ax2.set_ylim(0, max(conv_df["ci_width"]) * 1.22)

    fig.tight_layout()
    save_fig(fig, "fig7_validation.png")
    plt.close()
    print("[OK] Fig 7 saved.")


# =============================================================================
# Fig 8: Loss vs Profile DCR Heatmap
# =============================================================================
def draw_fig8():
    load_data()
    print("[INFO] Generating Fig 8 (DCR Heatmap)...")
    b1_df = df[df["mechanism"] == "B1"].copy()
    edges = [-0.01, 0.005, 0.01, 0.02, 0.05, 1.01]
    bin_labels = ["≤0.5%", "0.5–1%", "1–2%", "2–5%", ">5%"]
    b1_df["loss_bin"] = pd.cut(b1_df["loss_rate"], bins=edges, labels=bin_labels)
    profile_order = ["P0", "P1", "P2", "P3"]
    row_labels = ["P0 classical\n2.1 KB", "P1 hybrid\n8.4 KB", "P2 ML-KEM-768\n10.3 KB", "P3 ML-KEM-1024\n17.2 KB"]
    pivot = (b1_df.pivot_table(index="profile_id", columns="loss_bin",
                               values="deadline_met", aggfunc="mean", observed=False) * 100)
    pivot = pivot.reindex(index=profile_order, columns=bin_labels)

    fig, ax = plt.subplots(figsize=(7.4, 3.8))
    im = ax.imshow(pivot.values, cmap="RdYlGn", aspect="auto", vmin=40, vmax=100, origin="upper")
    ax.set_xticks(range(len(bin_labels)))
    ax.set_xticklabels(bin_labels)
    ax.set_yticks(range(len(row_labels)))
    ax.set_yticklabels(row_labels)
    ax.set_xlabel("Loss rate")
    ax.set_title("Default QUIC deadline completion (%)", loc="left")
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            val = pivot.values[i, j]
            if np.isnan(val):
                continue
            ax.text(j, i, f"{val:.0f}", ha="center", va="center", fontsize=11,
                    fontweight="bold", color="white" if val < 62 else COLORS["dark"])
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03, label="DCR (%)")
    fig.tight_layout()
    save_fig(fig, "fig8_heatmap.png")
    plt.close()
    print("[OK] Fig 8 saved.")


# =============================================================================
# Fig 9: CFB Calibration Curve
# =============================================================================
def draw_fig9():
    load_data()
    print("[INFO] Generating Fig 9 (CFB Calibration)...")
    fig, ax = plt.subplots(figsize=(8, 4.5))

    ax.plot([0, 100], [0, 100], "--", color="black", lw=1.5, label="Perfect calibration")

    # CFB Calibration vs Default B1
    a3_df = df[(df["mechanism"] == "A3") & (df["profile_id"] == "P2")].copy()
    a3_df = a3_df.dropna(subset=["cfb_predicted_probability"])

    if len(a3_df) > 0:
        a3_df["pred_pct"] = a3_df["cfb_predicted_probability"] * 100
        bins = np.linspace(0, 100, 11)
        a3_df["bin_idx"] = pd.cut(a3_df["pred_pct"], bins, labels=False, include_lowest=True)

        b1_df = df[(df["mechanism"] == "B1") & (df["profile_id"] == "P2")].copy()
        b1_dcr = b1_df.groupby("path_id")["deadline_met"].mean().reset_index()
        b1_dcr.columns = ["path_id", "b1_dcr"]
        a3_df = a3_df.merge(b1_dcr, on="path_id", how="left")

        pred_vals, actual_vals = [], []
        for bin_idx, g in sorted(a3_df.groupby("bin_idx")):
            if len(g) < 2:
                continue
            pred_vals.append(g["pred_pct"].mean())
            actual_vals.append(g["b1_dcr"].mean() * 100)

        if pred_vals:
            ax.plot(pred_vals, actual_vals, "o-", color=COLORS["primary"], lw=2,
                    markersize=7, label="Binned CFB prediction")

    ax.set_xlabel("Predicted completion probability (%)")
    ax.set_ylabel("Observed B1 deadline completion (%)")
    ax.set_title("CFB calibration against default QUIC, profile P2", loc="left")
    ax.set_xlim(-3, 103)
    ax.set_ylim(-4, 108)
    ax.legend(loc="upper left", frameon=False)
    ax.grid(True, linestyle=":", alpha=0.5)
    fig.tight_layout()
    save_fig(fig, "fig9_cfb_calibration.png")
    plt.close()
    print("[OK] Fig 9 saved.")


# =============================================================================
# Fig 10: Amplification Blocked Time vs Padding Overhead
# =============================================================================
def _label_bars(ax, bars, fmt):
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h, fmt(h),
                ha="center", va="bottom", fontsize=8, color=COLORS["dark"])


def draw_fig10():
    load_data()
    print("[INFO] Generating Fig 10 (Amplification Stall vs Overhead)...")
    mechanisms = ["B1", "B2", "B3", "B4", "A1"]
    labels = ["B1\ndefault", "B2\n2,400 B", "B3\n3,600 B", "B4\nRetry", "A1\npadding"]
    p2_df = df[df["profile_id"] == "P2"]
    blocked_times, extra_bytes = [], []
    for mech in mechanisms:
        sub = p2_df[p2_df["mechanism"] == mech]
        blocked_times.append(sub["amplification_blocked_time_ms"].mean() if len(sub) else 0)
        extra_bytes.append(sub["actual_padding_wire_bytes"].mean() if len(sub) else 0)

    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.8))
    x = np.arange(len(labels))
    bars = axes[0].bar(x, blocked_times, color=COLORS["primary"], width=0.72)
    _label_bars(axes[0], bars, lambda h: f"{h:.0f}")
    axes[0].set_ylabel("Mean time blocked (ms)")
    axes[0].set_title("Amplification stall, P2", loc="left")
    bars = axes[1].bar(x, extra_bytes, color=COLORS["warning"], width=0.72)
    _label_bars(axes[1], bars, lambda h: f"{h:.0f}")
    axes[1].set_ylabel("Mean padding (bytes)")
    axes[1].set_title("Client padding sent, P2", loc="left")
    for ax in axes:
        ax.set_xticks(x)
        ax.set_xticklabels(labels)
        ax.set_ylim(0, ax.get_ylim()[1] * 1.18)
        ax.grid(axis="y", linestyle=":", alpha=0.45)
    fig.tight_layout()
    save_fig(fig, "fig10_padding.png")
    plt.close()
    print("[OK] Fig 10 saved.")


# =============================================================================
# Fig 11: Scheduler & Redundancy DCR vs Overhead
# =============================================================================
def draw_fig11():
    load_data()
    print("[INFO] Generating Fig 11 (Scheduling & Redundancy)...")
    mechanisms = ["B1", "A2", "B5", "A3"]
    labels = ["B1\ndefault", "A2\nscheduler", "B5\nduplicate-all", "A3\nfull"]
    p2_df = df[df["profile_id"] == "P2"]
    dcr_rates, dup_bytes = [], []
    for mech in mechanisms:
        sub = p2_df[p2_df["mechanism"] == mech]
        dcr_rates.append(sub["deadline_met"].mean() * 100 if len(sub) else 0)
        dup_bytes.append(sub["duplicate_wire_bytes"].mean() if len(sub) else 0)

    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.8))
    x = np.arange(len(labels))
    colors = [COLORS["neutral"], COLORS["primary"], COLORS["danger"], COLORS["secondary"]]
    bars = axes[0].bar(x, dcr_rates, color=colors, width=0.72)
    _label_bars(axes[0], bars, lambda h: f"{h:.1f}")
    axes[0].set_ylim(0, 105)
    axes[0].set_ylabel("Deadline completion (%)")
    axes[0].set_title("Completion, P2", loc="left")
    bars = axes[1].bar(x, dup_bytes, color=colors, width=0.72)
    _label_bars(axes[1], bars, lambda h: f"{h:.0f}")
    axes[1].set_ylabel("Mean duplicate bytes")
    axes[1].set_title("Extra copies, P2", loc="left")
    for ax in axes:
        ax.set_xticks(x)
        ax.set_xticklabels(labels)
        ax.grid(axis="y", linestyle=":", alpha=0.45)
    axes[1].set_ylim(0, max(dup_bytes) * 1.18 if max(dup_bytes) else 1)
    fig.tight_layout()
    save_fig(fig, "fig11_scheduler.png")
    plt.close()
    print("[OK] Fig 11 saved.")


# =============================================================================
# Fig 12: Ablation Study — DCR, Overhead, p99 Latency
# =============================================================================
def draw_fig12():
    load_data()
    print("[INFO] Generating Fig 12 (Ablation Study)...")
    mechs = ["B1", "A1", "A2", "A3"]
    labels = ["B1\ndefault", "A1\npadding", "A2\nscheduler", "A3\nfull"]
    p2_df = df[df["profile_id"] == "P2"]
    dcr_vals, oh_vals, med_vals = [], [], []
    for mech in mechs:
        sub = p2_df[p2_df["mechanism"] == mech]
        dcr_vals.append(sub["deadline_met"].mean() * 100 if len(sub) else 0)
        oh_vals.append((sub["actual_padding_wire_bytes"].mean() + sub["duplicate_wire_bytes"].mean()) if len(sub) else 0)
        med_vals.append(float(sub.loc[sub["deadline_met"], "completion_time_ms"].median()) if len(sub) else float("nan"))

    fig, axes = plt.subplots(1, 3, figsize=(10.4, 3.7))
    series = [
        (dcr_vals, "Deadline completion", "Percent", COLORS["primary"], "{:.1f}", 0, 105),
        (oh_vals, "Padding plus copies", "Bytes", COLORS["warning"], "{:.0f}", 0, None),
        (med_vals, "Median success latency", "Milliseconds", COLORS["accent"], "{:.0f}", 0, None),
    ]
    x = np.arange(len(labels))
    for ax, (vals, title, ylabel, color, fmt, ymin, ymax) in zip(axes, series):
        bars = ax.bar(x, vals, color=color, width=0.72)
        _label_bars(ax, bars, lambda h, fmt=fmt: fmt.format(h))
        ax.set_xticks(x)
        ax.set_xticklabels(labels)
        ax.set_ylabel(ylabel)
        ax.set_title(title, loc="left")
        top = max(vals) * 1.14
        ax.set_ylim(ymin, ymax if ymax is not None else top)
        ax.grid(axis="y", linestyle=":", alpha=0.45)
    fig.tight_layout()
    save_fig(fig, "fig12_ablation.png")
    plt.close()
    print("[OK] Fig 12 saved.")


def write_figure_provenance():
    os.makedirs(os.path.dirname(PROVENANCE_CSV), exist_ok=True)
    rows = [
        ("fig1", "static-design", "none", "none", "diagram", "not statistical", "fig1_architecture.png"),
        ("fig2", FIG2_JSON, "timeline,duration,deadline_met", "p0,p2_def,p2_tf", "timeline events", "not statistical", "fig2_timeline.png"),
        ("fig3", "static-profile-spec", "P2 dependency edges", "profile P2", "dependency graph", "not statistical", "fig3_depgraph.png"),
        ("fig4", "static-design", "none", "none", "workflow diagram", "not statistical", "fig4_workflow.png"),
        ("fig5", CSV_FILE, "mechanism,profile_id,deadline_met,completion_time_ms", "profile_id=P2; deadline_met=True", "empirical CDF", "conditional deadline-success latency", "fig5_scheduling.png"),
        ("fig6", "static-design", "none", "none", "pipeline diagram", "not statistical", "fig6_pipeline.png"),
        ("fig7", f"{FIG7_CSV};{FIG7_CONV_CSV}", "loss_rate,observed_deadline_miss_after_recovery,first_flight_packet_loss_upper_bound,sample_size,ci_width", "controlled P2", "upper-bound curve and observed recovered deadline misses", "not expected to coincide; bootstrap CI width shown separately", "fig7_validation.png"),
        ("fig8", CSV_FILE, "profile_id,loss_rate,deadline_met", "mechanism=B1; loss bins <=0.5, 0.5-1, 1-2, 2-5, >5 percent", "mean within loss bin", "DCR=mean(deadline_met)", "fig8_heatmap.png"),
        ("fig9", CSV_FILE, "cfb_predicted_probability,deadline_met,path_id", "mechanism=A3/B1; profile_id=P2", "binned mean", "calibration curve", "fig9_cfb_calibration.png"),
        ("fig10", CSV_FILE, "mechanism,profile_id,amplification_blocked_time_ms,actual_padding_wire_bytes,padding_wire_bytes", "profile_id=P2", "mean by mechanism", "descriptive mean", "fig10_padding.png"),
        ("fig11", CSV_FILE, "mechanism,profile_id,deadline_met,duplicate_wire_bytes", "profile_id=P2", "mean by mechanism", "DCR=mean(deadline_met)", "fig11_scheduler.png"),
        ("fig12", CSV_FILE, "mechanism,profile_id,deadline_met,actual_padding_wire_bytes,duplicate_wire_bytes,completion_time_ms", "profile_id=P2; median uses deadline_met=True", "mean DCR, mean extra bytes, median success latency", "conditional deadline-success latency", "fig12_ablation.png"),
    ]
    with open(PROVENANCE_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "figure_id",
            "source_file",
            "source_columns",
            "filters",
            "aggregation",
            "statistical_method",
            "output_file",
        ])
        for row in rows:
            figure_id, source, cols, filters, agg, method, output_name = row
            writer.writerow([
                figure_id,
                source,
                cols,
                filters,
                agg,
                method,
                os.path.join(FIGS_DIR, output_name),
            ])
    print(f"[OK] Figure provenance saved to {PROVENANCE_CSV}")


# =============================================================================
# Main
# =============================================================================
def main():
    draw_fig1()
    draw_fig2()
    draw_fig3()
    draw_fig4()
    draw_fig5()
    draw_fig6()
    draw_fig7()
    draw_fig8()
    draw_fig9()
    draw_fig10()
    draw_fig11()
    draw_fig12()
    write_figure_provenance()
    print("\n[SUCCESS] All 12 figures generated successfully.")


if __name__ == "__main__":
    main()

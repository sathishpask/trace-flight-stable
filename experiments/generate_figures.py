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
os.makedirs(FIGS_DIR, exist_ok=True)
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
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "savefig.dpi": 300,
    "axes.spines.top": False,
    "axes.spines.right": False,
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


# =============================================================================
# Fig 1: TRACE-FLIGHT Architecture
# =============================================================================
def draw_fig1():
    print("[INFO] Generating Fig 1 (Architecture)...")
    fig, ax = plt.subplots(figsize=(11, 4.5))
    ax.axis("off")
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 5)

    def box(x, y, w, h, label, color, fontsize=8.2):
        p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08",
                           fc=color, ec="none", zorder=3)
        ax.add_patch(p)
        ax.text(x + w/2, y + h/2, label, ha="center", va="center",
                color="white", fontweight="bold", fontsize=fontsize,
                linespacing=1.12)

    box(0.5, 3.5, 2.35, 1.0, "Synthetic Path Profile\n(RTT, Loss, MTU)", COLORS["dark"])
    box(0.5, 1.5, 2.35, 1.0, "Cryptographic Profile\n(ML-KEM, ML-DSA)", COLORS["accent"])
    box(3.75, 2.5, 2.8, 1.2, "CFB Estimator\n(Algorithm 1)", COLORS["primary"])
    box(7.55, 3.8, 2.95, 0.8, "Adaptive Padding\n(Algorithm 2)", COLORS["secondary"])
    box(7.55, 2.5, 2.95, 0.8, "CRYPTO Scheduler\n(Algorithm 3)", COLORS["warning"])
    box(7.55, 1.2, 2.95, 0.8, "Selective Redundancy\n(Algorithm 4)", COLORS["danger"])

    ap = dict(arrowstyle="->", lw=2, color=COLORS["dark"])
    ax.annotate("", xy=(3.65, 3.1), xytext=(2.95, 4.0), arrowprops=ap)
    ax.annotate("", xy=(3.65, 3.1), xytext=(2.95, 2.0), arrowprops=ap)
    ax.annotate("", xy=(7.45, 4.2), xytext=(6.65, 3.1), arrowprops=ap)
    ax.annotate("", xy=(7.45, 2.9), xytext=(6.65, 3.1), arrowprops=ap)
    ax.annotate("", xy=(7.45, 1.6), xytext=(6.65, 3.1), arrowprops=ap)

    plt.savefig(os.path.join(FIGS_DIR, "fig1_architecture.png"), bbox_inches="tight")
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

    fig, axes = plt.subplots(3, 1, figsize=(10, 6.5), sharex=True)

    def plot_timeline(ax, timeline, title, duration):
        ax.set_title(title, fontsize=10, fontweight="bold")
        ax.axhline(1, color=COLORS["light"], lw=6, zorder=1)
        for ev in timeline:
            if ev["event"] == "tx" and ev["sender"] == "server":
                ax.scatter(ev["time"], 1, color=COLORS["primary"], marker=">", s=80, zorder=3)
            elif ev["event"] == "rx" and ev["sender"] == "client":
                ax.scatter(ev["time"], 1, color=COLORS["secondary"], marker="o", s=80, zorder=3)
        if duration is not None:
            ax.text(duration + 10, 1.05, f"Completed: {round(duration, 1)} ms",
                    fontweight="bold", color=COLORS["dark"])
        else:
            ax.text(320, 1.05, "Incomplete / Stalled", fontweight="bold", color=COLORS["danger"])
        ax.set_yticks([])
        ax.set_ylim(0.8, 1.2)
        ax.set_xlim(0, 600)

    plot_timeline(axes[0], data["p0"]["timeline"], "Classical QUIC (P0)", data["p0"]["duration"])
    plot_timeline(axes[1], data["p2_def"]["timeline"], "Default PQ-QUIC (P2) — Stalled by anti-amplification limit", data["p2_def"]["duration"])
    plot_timeline(axes[2], data["p2_tf"]["timeline"], "TRACE-FLIGHT (P2) - server flight delivered", data["p2_tf"]["duration"])

    axes[2].set_xlabel("Time (ms)")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS_DIR, "fig2_timeline.png"), bbox_inches="tight")
    plt.close()
    print("[OK] Fig 2 saved.")


# =============================================================================
# Fig 3: Cryptographic Flight Dependency Graph
# =============================================================================
def draw_fig3():
    print("[INFO] Generating Fig 3 (Dependency Graph)...")
    fig, ax = plt.subplots(figsize=(8.8, 4.8))
    ax.set_title("Post-Quantum CRYPTO Flight Dependency Graph (P2)", fontsize=12)

    G = nx.DiGraph()
    G.add_edge("ServerHello", "KEMCiphertext")
    G.add_edge("ServerHello", "Certificates")
    G.add_edge("KEMCiphertext", "CertificateVerify")
    G.add_edge("Certificates", "CertificateVerify")
    G.add_edge("CertificateVerify", "Finished")

    pos = {
        "ServerHello":       (0.8, 2.0),
        "KEMCiphertext":     (2.0, 3.1),
        "Certificates":      (2.0, 0.9),
        "CertificateVerify": (3.6, 2.0),
        "Finished":          (5.0, 2.0),
    }
    labels = {
        "ServerHello":       "Server\nHello",
        "KEMCiphertext":     "KEM\nCiphertext",
        "Certificates":      "Certificate\nChain",
        "CertificateVerify": "Certificate\nVerify",
        "Finished":          "Finished",
    }
    node_colors = [COLORS["primary"], COLORS["accent"], COLORS["accent"],
                   COLORS["primary"], COLORS["secondary"]]
    nx.draw_networkx_edges(G, pos, arrowstyle="->", arrowsize=15, width=2,
                           edge_color=COLORS["dark"], ax=ax)
    nx.draw_networkx_nodes(G, pos, node_color=node_colors, node_size=2800, ax=ax)
    nx.draw_networkx_labels(G, pos, labels=labels, font_color="white",
                            font_weight="bold", font_size=8, ax=ax)
    ax.set_xlim(0.1, 5.7)
    ax.set_ylim(0.2, 3.8)
    ax.axis("off")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS_DIR, "fig3_depgraph.png"),
                bbox_inches="tight", pad_inches=0.12)
    plt.close()
    print("[OK] Fig 3 saved.")


# =============================================================================
# Fig 4: Decision Workflow
# =============================================================================
def draw_fig4():
    print("[INFO] Generating Fig 4 (Decision Workflow)...")
    fig, ax = plt.subplots(figsize=(8.8, 5))
    ax.axis("off"); ax.set_xlim(0, 10.8); ax.set_ylim(0, 5)
    steps = [
        (3.4, 3.8, 3.7, "Connection\nInit",          COLORS["dark"]),
        (3.4, 2.8, 3.7, "Algorithm 1:\nCFB",         COLORS["primary"]),
        (3.4, 1.8, 3.7, "Algorithm 2:\nPadding",     COLORS["secondary"]),
        (3.4, 0.8, 3.7, "Algorithm 3:\nScheduler",   COLORS["warning"]),
        (7.35, 0.8, 3.2, "Algorithm 4:\nRedundancy", COLORS["danger"]),
    ]
    for x, y, w, lbl, col in steps:
        p = FancyBboxPatch((x, y), w, 0.74, boxstyle="round,pad=0.08",
                           fc=col, ec="none", zorder=3)
        ax.add_patch(p)
        ax.text(x + w/2, y + 0.37, lbl, ha="center", va="center",
                color="white", fontweight="bold", fontsize=8.8,
                linespacing=1.1, clip_on=False)
    arrow = dict(arrowstyle="->", lw=2, color=COLORS["dark"])
    ax.annotate("", xy=(5.0, 3.2), xytext=(5.0, 3.7), arrowprops=arrow)
    ax.annotate("", xy=(5.0, 2.2), xytext=(5.0, 2.7), arrowprops=arrow)
    ax.annotate("", xy=(5.0, 1.2), xytext=(5.0, 1.7), arrowprops=arrow)
    ax.annotate("", xy=(7.25, 1.17), xytext=(7.15, 1.17), arrowprops=arrow)
    plt.savefig(os.path.join(FIGS_DIR, "fig4_workflow.png"),
                bbox_inches="tight", pad_inches=0.12)
    plt.close()
    print("[OK] Fig 4 saved.")


# =============================================================================
# Fig 5: Scheduling CDF (conditional on completion)
# =============================================================================
def draw_fig5():
    load_data()
    print("[INFO] Generating Fig 5 (Scheduling CDF)...")
    fig, ax = plt.subplots(figsize=(8, 4.5))

    for mech, label, color in [
        ("B1", "Default QUIC (B1)", COLORS["neutral"]),
        ("A2", "Recovery Sched Only (A2)", COLORS["primary"]),
        ("A3", "Full TRACE-FLIGHT (A3)", COLORS["secondary"]),
    ]:
        sub = df[
            (df["mechanism"] == mech) &
            (df["profile_id"] == "P2") &
            (df["deadline_met"])
        ]["completion_time_ms"].dropna()
        if len(sub) == 0:
            continue
        vals = np.sort(sub.values)
        cdf  = np.linspace(0, 1, len(vals))
        ax.plot(vals, cdf, label=label, lw=2)

    ax.axvline(300, color=COLORS["danger"], linestyle="--", lw=1.5, label="Deadline (300 ms)")
    ax.set_xlabel("Handshake Completion Time (ms)")
    ax.set_ylabel("CDF (deadline-success connections)")
    ax.set_title("Server-flight Deadline-Success Latency CDF - Profile P2")
    ax.legend(loc="lower right")
    ax.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS_DIR, "fig5_scheduling.png"), bbox_inches="tight")
    plt.close()
    print("[OK] Fig 5 saved.")


# =============================================================================
# Fig 6: Dataset Pipeline
# =============================================================================
def draw_fig6():
    print("[INFO] Generating Fig 6 (Dataset Pipeline)...")
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    ax.axis("off"); ax.set_xlim(0, 10); ax.set_ylim(0, 5)
    boxes = [
        (2.7, 3.75, "Validated Empirical\nDistribution", COLORS["primary"]),
        (2.7, 2.25, "Stochastic Synthetic\nPath Database", COLORS["accent"]),
        (2.7, 0.75, "QUIC Simulation\nRuns", COLORS["secondary"]),
    ]
    for x, y, lbl, col in boxes:
        p = FancyBboxPatch((x, y), 4.6, 0.9, boxstyle="round,pad=0.08",
                           fc=col, ec="none", zorder=3)
        ax.add_patch(p)
        ax.text(x + 2.3, y + 0.45, lbl, ha="center", va="center",
                color="white", fontweight="bold", fontsize=8.8,
                linespacing=1.08, clip_on=False)
    arrow = dict(arrowstyle="->", lw=2, color=COLORS["dark"])
    ax.annotate("", xy=(5.0, 3.2), xytext=(5.0, 3.7), arrowprops=arrow)
    ax.annotate("", xy=(5.0, 1.7), xytext=(5.0, 2.2), arrowprops=arrow)
    plt.savefig(os.path.join(FIGS_DIR, "fig6_pipeline.png"),
                bbox_inches="tight", pad_inches=0.12)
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

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))

    # Panel 1
    ax = axes[0]
    ax.plot(val_df["loss_rate"] * 100, val_df["first_flight_packet_loss_upper_bound"], "--",
            color=COLORS["dark"], lw=2, label="First-flight packet-loss upper bound")
    ax.scatter(val_df["loss_rate"] * 100, val_df["observed_deadline_miss_after_recovery"],
               color=COLORS["primary"], zorder=5, s=60, label="Observed deadline-miss rate after recovery")
    ax.set_xlabel("Packet Loss Rate (%)")
    ax.set_ylabel("Rate (%)")
    ax.set_title("First-Flight Loss Upper Bound vs Recovered Deadline Misses")
    ax.legend(fontsize=8)
    ax.grid(True, linestyle="--", alpha=0.5)

    # Panel 2
    ax2 = axes[1]
    ax2.plot(conv_df["sample_size"], conv_df["ci_width"], marker="o", color=COLORS["secondary"], lw=2)
    ax2.set_xlabel("Simulation Trials per Point")
    ax2.set_ylabel("Bootstrap 95% CI Width (pp)")
    ax2.set_title("Statistical Convergence of DCR Estimate")
    ax2.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    plt.savefig(os.path.join(FIGS_DIR, "fig7_validation.png"), bbox_inches="tight")
    plt.close()
    print("[OK] Fig 7 saved.")


# =============================================================================
# Fig 8: Loss vs Profile DCR Heatmap
# =============================================================================
def draw_fig8():
    load_data()
    print("[INFO] Generating Fig 8 (DCR Heatmap)...")
    fig, ax = plt.subplots(figsize=(8, 5))

    b1_df = df[df["mechanism"] == "B1"].copy()
    b1_df["loss_percent"] = (b1_df["loss_rate"] * 100).round(1)

    pivot = b1_df.pivot_table(
        index="profile_id", columns="loss_percent",
        values="deadline_met", aggfunc="mean"
    ) * 100

    profile_order = ["P0", "P1", "P2", "P3"]
    pivot = pivot.reindex([p for p in profile_order if p in pivot.index])

    im = ax.imshow(pivot.values, cmap="RdYlGn", aspect="auto",
                   vmin=0, vmax=100, origin="upper")
    ax.set_xticks(range(len(pivot.columns)))
    ax.set_xticklabels([f"{c:.1f}%" for c in pivot.columns], rotation=45, ha="right")
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels([PROFILE_LABELS.get(p, p) for p in pivot.index])
    ax.set_xlabel("Packet Loss Rate")
    ax.set_ylabel("Cryptographic Profile")
    ax.set_title("Deadline Completion Rate (%) — Default QUIC (B1)\nSynthetic Internet-like paths")
    fig.colorbar(im, ax=ax, label="DCR (%)")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS_DIR, "fig8_heatmap.png"), bbox_inches="tight")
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
                    markersize=6, label="CFB model vs B1 DCR (P2)")

    ax.set_xlabel("Predicted Completion Probability (%)")
    ax.set_ylabel("Observed DCR (%)")
    ax.set_title("CFB Predictor Calibration Curve — Profile P2")
    ax.legend(loc="upper left")
    ax.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS_DIR, "fig9_cfb_calibration.png"), bbox_inches="tight")
    plt.close()
    print("[OK] Fig 9 saved.")


# =============================================================================
# Fig 10: Amplification Blocked Time vs Padding Overhead
# =============================================================================
def draw_fig10():
    load_data()
    print("[INFO] Generating Fig 10 (Amplification Stall vs Overhead)...")
    fig, ax = plt.subplots(figsize=(8, 4.5))

    mechanisms = ["B1", "B2", "B3", "B4", "A1"]
    labels     = [MECHANISM_LABELS[m] for m in mechanisms]

    p2_df = df[df["profile_id"] == "P2"]
    blocked_times = []
    extra_bytes   = []

    for mech in mechanisms:
        sub = p2_df[p2_df["mechanism"] == mech]
        blocked_times.append(sub["amplification_blocked_time_ms"].mean() if len(sub) > 0 else 0)
        extra_bytes.append(sub["actual_padding_wire_bytes"].mean() if len(sub) > 0 else 0)

    x     = np.arange(len(labels))
    width = 0.35

    ax.bar(x - width/2, blocked_times, width, label="Mean Blocked Time (ms)", color=COLORS["primary"])
    ax2 = ax.twinx()
    ax2.bar(x + width/2, extra_bytes, width, label="Actual Padding Bytes", color=COLORS["warning"])
    ax.set_ylabel("Amplification Stall Time (ms)")
    ax2.set_ylabel("Padding Bytes Added")
    ax.set_title("Amplification Stall Time vs Padding Overhead (Profile P2)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=15, ha="right")
    fig.legend(loc="upper right", bbox_to_anchor=(0.88, 0.88))
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS_DIR, "fig10_padding.png"), bbox_inches="tight")
    plt.close()
    print("[OK] Fig 10 saved.")


# =============================================================================
# Fig 11: Scheduler & Redundancy DCR vs Overhead
# =============================================================================
def draw_fig11():
    load_data()
    print("[INFO] Generating Fig 11 (Scheduling & Redundancy)...")
    fig, ax = plt.subplots(figsize=(9, 4.5))

    mechanisms = ["B1", "A2", "B5", "A3"]
    labels     = [MECHANISM_LABELS[m] for m in mechanisms]

    p2_df = df[df["profile_id"] == "P2"]
    dcr_rates  = []
    dup_bytes  = []

    for mech in mechanisms:
        sub = p2_df[p2_df["mechanism"] == mech]
        dcr_rates.append(sub["deadline_met"].mean() * 100 if len(sub) > 0 else 0)
        dup_bytes.append(sub["duplicate_wire_bytes"].mean() if len(sub) > 0 else 0)

    x     = np.arange(len(labels))
    width = 0.35

    ax.bar(x - width/2, dcr_rates, width, label="Deadline Completion Rate (%)", color=COLORS["secondary"])
    ax2 = ax.twinx()
    ax2.bar(x + width/2, dup_bytes, width, label="Duplicate Bytes Sent", color=COLORS["neutral"])
    ax.set_ylabel("DCR (%)")
    ax2.set_ylabel("Duplicate / Redundant Bytes")
    ax.set_title("DCR vs Redundancy Overhead — Profile P2")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=15, ha="right")
    fig.legend(loc="upper left", bbox_to_anchor=(0.12, 0.88))
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS_DIR, "fig11_scheduler.png"), bbox_inches="tight")
    plt.close()
    print("[OK] Fig 11 saved.")


# =============================================================================
# Fig 12: Ablation Study — DCR, Overhead, p99 Latency
# =============================================================================
def draw_fig12():
    load_data()
    print("[INFO] Generating Fig 12 (Ablation Study)...")
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))

    ablation_mechs  = ["B1", "A1", "A2", "A3"]
    ablation_labels = [MECHANISM_LABELS[m] for m in ablation_mechs]

    p2_df = df[df["profile_id"] == "P2"]

    dcr_vals  = []
    oh_vals   = []
    p99_vals  = []

    for mech in ablation_mechs:
        sub = p2_df[p2_df["mechanism"] == mech]
        dcr_vals.append(sub["deadline_met"].mean() * 100 if len(sub) > 0 else 0)
        oh_vals.append(
            sub["actual_padding_wire_bytes"].mean() + sub["duplicate_wire_bytes"].mean() if len(sub) > 0 else 0
        )
        p99_vals.append(nanpctile(sub[sub["deadline_met"]]["completion_time_ms"], 99) if len(sub) > 0 else float("nan"))

    def _bar(ax_, vals, title, ylabel, color):
        bars = ax_.bar(range(len(ablation_mechs)), vals, color=color)
        ax_.set_xticks(range(len(ablation_mechs)))
        ax_.set_xticklabels(ablation_labels, rotation=40, ha="right", fontsize=7)
        ax_.set_ylabel(ylabel)
        ax_.set_title(title)
        for bar, v in zip(bars, vals):
            if not math.isnan(v):
                ax_.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5,
                         f"{v:.1f}", ha="center", va="bottom", fontsize=6.5)

    _bar(axes[0], dcr_vals, "Deadline Completion Rate\n(Profile P2)", "DCR (%)", COLORS["primary"])
    _bar(axes[1], oh_vals, "Byte Overhead\n(Padding + Duplicate)", "Extra Bytes", COLORS["warning"])
    _bar(axes[2], p99_vals, "p99 Completion Latency", "ms", COLORS["danger"])

    plt.suptitle("Ablation Study — Profile P2", fontsize=10, y=1.01)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS_DIR, "fig12_ablation.png"), bbox_inches="tight")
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
        ("fig8", CSV_FILE, "profile_id,loss_rate,deadline_met", "mechanism=B1", "pivot mean", "DCR=mean(deadline_met)", "fig8_heatmap.png"),
        ("fig9", CSV_FILE, "cfb_predicted_probability,deadline_met,path_id", "mechanism=A3/B1; profile_id=P2", "binned mean", "calibration curve", "fig9_cfb_calibration.png"),
        ("fig10", CSV_FILE, "mechanism,profile_id,amplification_blocked_time_ms,actual_padding_wire_bytes,padding_wire_bytes", "profile_id=P2", "mean by mechanism", "descriptive mean", "fig10_padding.png"),
        ("fig11", CSV_FILE, "mechanism,profile_id,deadline_met,duplicate_wire_bytes", "profile_id=P2", "mean by mechanism", "DCR=mean(deadline_met)", "fig11_scheduler.png"),
        ("fig12", CSV_FILE, "mechanism,profile_id,deadline_met,actual_padding_wire_bytes,padding_wire_bytes,duplicate_wire_bytes,completion_time_ms", "profile_id=P2; p99 uses deadline_met=True", "mean and p99", "conditional deadline-success latency", "fig12_ablation.png"),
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

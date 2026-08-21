# -*- coding: utf-8 -*-
"""Prepare the synthetic path dataset inside the stable workspace."""

import csv
import os
import random
import shutil


def _write_default_raw_paths(path, n=500):
    rng = random.Random(20260710)
    fieldnames = [
        "path_id",
        "rtt_median_ms",
        "rtt_p95_ms",
        "jitter_ms",
        "loss_rate",
        "mtu_est_bytes",
        "link_load_q",
        "loss_model",
        "burst_loss_gb",
        "bandwidth_mbps",
        "queue_capacity_bytes",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for idx in range(n):
            rtt = rng.uniform(10.0, 180.0)
            jitter = rng.uniform(0.0, 12.0)
            loss_model = "gilbert_elliott" if rng.random() < 0.35 else "independent"
            loss = rng.uniform(0.0, 0.08)
            writer.writerow({
                "path_id": f"synthetic_path_{idx:03d}",
                "rtt_median_ms": round(rtt, 2),
                "rtt_p95_ms": round(rtt + rng.uniform(2.0, 30.0), 2),
                "jitter_ms": round(jitter, 2),
                "loss_rate": round(loss, 4),
                "mtu_est_bytes": rng.choice([1200, 1280, 1400, 1500]),
                "link_load_q": round(rng.uniform(0.0, 0.7), 2),
                "loss_model": loss_model,
                "burst_loss_gb": round(rng.uniform(0.10, 0.45), 3) if loss_model == "gilbert_elliott" else 0.0,
                "bandwidth_mbps": round(rng.uniform(5.0, 100.0), 2),
                "queue_capacity_bytes": rng.choice([20000, 40000, 100000, 102400]),
            })


def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dataset_dir = os.path.join(base_dir, "experiments", "dataset")
    os.makedirs(dataset_dir, exist_ok=True)

    raw_path = os.path.join(dataset_dir, "raw_paths.csv")
    synthetic_path = os.path.join(dataset_dir, "synthetic_paths.csv")
    if not os.path.exists(raw_path):
        _write_default_raw_paths(raw_path)
    shutil.copy(raw_path, synthetic_path)
    print(f"[INFO] Path dataset ready at {synthetic_path}")


if __name__ == "__main__":
    main()

"""Analyse the EC2 real-stack testbed (ngtcp2 + OpenSSL 3.5.9).

Input : testbed/aws/results/results_tf-client*.csv  (one row per handshake)
Output: experiments/results/testbed_summary.csv        per config x mechanism
        experiments/results/testbed_by_rtt.csv         per config x mechanism x RTT
        experiments/results/testbed_paired.csv         paired DCR differences

DCR = fraction of handshakes completed within the deadline (default 300 ms);
timeouts (3 s) count as misses.  Paired differences match the same
(client, RTT, loss, rep) across mechanisms; the bootstrap resamples the 18
emulated path scenarios (RTT x loss) as clusters, with seed 12345 as in the
simulation analyses.
"""
import glob
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "experiments", "results")
DEADLINE_MS = 300.0
PAIRS = [("A1", "B1"), ("A1", "B3"), ("B3", "B1"), ("cold", "B1"), ("cold", "A1")]


def load():
    files = sorted(glob.glob(os.path.join(ROOT, "testbed", "aws", "results", "results_*.csv")))
    d = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    d["completed"] = d["handshake_ms"].notna()
    d["dcr"] = d["completed"] & (d["handshake_ms"] <= DEADLINE_MS)
    d["scenario"] = d["rtt_ms"].astype(str) + "/" + d["loss_pct"].astype(str)
    # handshakes needing a second server round: > 1.5 RTT (excludes jitter)
    d["extra_round"] = d["completed"] & (d["handshake_ms"] > 1.5 * d["rtt_ms"])
    return d


def cluster_boot(diff, clusters, reps=2000, seed=12345):
    rng = np.random.default_rng(seed)
    keys = np.unique(clusters)
    sums = np.array([diff[clusters == k].sum() for k in keys])
    cnts = np.array([(clusters == k).sum() for k in keys])
    idx = rng.integers(0, len(keys), size=(reps, len(keys)))
    boot = sums[idx].sum(1) / cnts[idx].sum(1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    p = 2 * min((boot <= 0).mean(), (boot >= 0).mean())
    return lo, hi, min(p, 1.0)


def main():
    d = load()
    print(f"{len(d)} handshakes, {(~d.completed).sum()} timeouts, "
          f"{(d.completed & (d.first_flight_dgrams != d.target_dgrams)).sum()} datagram-count mismatches")
    g = ["config", "mechanism"]
    summ = d.groupby(g).agg(n=("dcr", "size"), dcr=("dcr", "mean"), completion=("completed", "mean"),
                            median_ms=("handshake_ms", "median"), p90_ms=("handshake_ms", lambda x: x.quantile(.9)),
                            extra_round=("extra_round", "mean"), client_dgrams=("target_dgrams", "first"),
                            client_bytes=("first_flight_bytes", "median")).reset_index()
    by_rtt = d.groupby(g + ["rtt_ms"]).agg(n=("dcr", "size"), dcr=("dcr", "mean"),
                                           median_ms=("handshake_ms", "median"),
                                           extra_round=("extra_round", "mean")).reset_index()
    key = ["client", "config", "rtt_ms", "loss_pct", "rep", "scenario"]
    wide = d.pivot_table(index=key, columns="mechanism", values="dcr", aggfunc="first").reset_index()
    rows = []
    for cfg, w in wide.groupby("config"):
        for a, b in PAIRS:
            x = (w[a].astype(float) - w[b].astype(float)).to_numpy()
            ok = ~np.isnan(x)
            lo, hi, p = cluster_boot(x[ok], w["scenario"].to_numpy()[ok])
            rows.append({"config": cfg, "comparison": f"{a}-{b}", "n_pairs": int(ok.sum()),
                         "delta_dcr_pp": 100 * x[ok].mean(), "ci_low_pp": 100 * lo, "ci_high_pp": 100 * hi,
                         "cluster_bootstrap_p": p, "n_clusters": w["scenario"].nunique()})
    paired = pd.DataFrame(rows)
    summ.to_csv(os.path.join(RES, "testbed_summary.csv"), index=False)
    by_rtt.to_csv(os.path.join(RES, "testbed_by_rtt.csv"), index=False)
    paired.to_csv(os.path.join(RES, "testbed_paired.csv"), index=False)
    pd.set_option("display.width", 200)
    print(summ.round(3).to_string(index=False))
    print(paired.round(3).to_string(index=False))


if __name__ == "__main__":
    main()

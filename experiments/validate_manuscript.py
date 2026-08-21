# -*- coding: utf-8 -*-
"""Validate manuscript claims against saved result artifacts."""

import os
import re
import sys

import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
RESULTS_PATH = os.path.join(BASE_DIR, "results", "pq_flighttrace.csv")
OUT_PATH = os.path.join(ROOT_DIR, "validation", "manuscript_consistency_report.md")
MANUSCRIPT_DIR = os.path.join(ROOT_DIR, "manuscript")
PARENT_MANUSCRIPT = os.path.join(os.path.dirname(ROOT_DIR), "trace_flight_main.tex")


def _read_manuscript_text():
    files = []
    parts = []
    if os.path.isdir(MANUSCRIPT_DIR):
        for root, _, names in os.walk(MANUSCRIPT_DIR):
            for name in names:
                if name.lower().endswith((".md", ".tex", ".txt")):
                    files.append(os.path.join(root, name))
    if os.path.isfile(PARENT_MANUSCRIPT):
        files.append(PARENT_MANUSCRIPT)
    for path in files:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            parts.append(f.read())
    if not files:
        return None, []
    return "\n".join(parts), files


def main():
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    lines = ["# Manuscript Consistency Report", ""]
    if os.path.exists(RESULTS_PATH):
        df = pd.read_csv(RESULTS_PATH)
        lines.extend([
            f"Full result rows: {len(df)}",
            f"Paths: {df['path_id'].nunique() if 'path_id' in df else 'missing'}",
            f"Profiles: {df['profile_id'].nunique() if 'profile_id' in df else 'missing'}",
            f"Mechanisms: {df['mechanism'].nunique() if 'mechanism' in df else 'missing'}",
            f"Seeds per path/profile/mechanism: {df.groupby(['path_id','profile_id','mechanism']).size().min() if set(['path_id','profile_id','mechanism']).issubset(df.columns) else 'missing'}",
            "",
        ])
    else:
        lines.extend(["Full result CSV not found.", ""])

    text, files = _read_manuscript_text()
    if text is None:
        lines.extend([
            "Status: **LIMITED**",
            "",
            "No `manuscript/` directory exists in the stable workspace, so no manuscript claims could be audited.",
            "This is a remaining project limitation, not a pass.",
        ])
    elif not files:
        lines.extend([
            "Status: **LIMITED**",
            "",
            "`manuscript/` exists but contains no `.md`, `.tex`, or `.txt` files.",
        ])
    else:
        issues = []
        if "RIPE Atlas" in text and "synthetic" in text.lower():
            issues.append("Synthetic paths appear near RIPE Atlas terminology; verify the study is not described as real-trace evaluation.")
        if re.search(r"full\s+QUIC\s+handshake|handshake\s+completion", text, re.I):
            issues.append("Manuscript uses handshake-completion language; ensure it says server-flight delivery unless Client Finished is modelled.")
        if "160,000" not in text and "160000" not in text:
            issues.append("The regenerated full sweep row count of 160,000 is not stated exactly.")
        if "deadline" not in text.lower() or "DCR" not in text:
            issues.append("DCR/deadline semantics are not clearly visible in manuscript text.")
        required_claims = [
            "oracle-assisted", "77.21", "86.545", "0.105 percentage points",
            "does not statistically outperform adaptive padding alone",
            "synthetic stress-test paths", "not a directly deployable QUIC extension",
        ]
        forbidden_claims = [
            "Markov-binomial", "real-world socket", "confirms mathematical accuracy",
            "high model fidelity", "Journal of Network and Computer Applications",
        ]
        lower_text = re.sub(r"\s+", " ", text.lower())
        for claim in required_claims:
            if claim.lower() not in lower_text:
                issues.append(f"Required corrected claim missing: {claim}")
        for claim in forbidden_claims:
            if claim.lower() in lower_text:
                issues.append(f"Forbidden overstated or stale claim remains: {claim}")

        lines.extend([
            f"Status: **{'PASSED' if not issues else 'FAILED'}**",
            "",
            "Files inspected:",
            *[f"- `{os.path.relpath(p, ROOT_DIR)}`" for p in files],
            "",
            "Issues:",
        ])
        if issues:
            lines.extend([f"- {issue}" for issue in issues])
        else:
            lines.append("- None found by automated text checks.")

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"[INFO] Manuscript consistency report saved to {OUT_PATH}")


if __name__ == "__main__":
    main()

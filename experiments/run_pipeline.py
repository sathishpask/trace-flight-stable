# -*- coding: utf-8 -*-
"""One-command reproducibility pipeline for TRACE-FLIGHT."""

import importlib
import json
import os
import subprocess
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
VALIDATION_DIR = os.path.join(ROOT_DIR, "validation")
PYTEST_OUT = os.path.join(VALIDATION_DIR, "pytest_output.txt")
VALIDATION_JSON = os.path.join(VALIDATION_DIR, "validation_report.json")


def _run(cmd, label):
    print(f"[PIPELINE] {label}: {' '.join(cmd)}", flush=True)
    start = time.time()
    proc = subprocess.run(
        cmd,
        cwd=ROOT_DIR,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    elapsed = time.time() - start
    print(proc.stdout, flush=True)
    print(f"[PIPELINE] {label} exited {proc.returncode} in {elapsed:.2f}s", flush=True)
    return proc


def environment_check():
    required = ["pandas", "numpy", "matplotlib", "networkx", "pytest"]
    missing = []
    for name in required:
        try:
            importlib.import_module(name)
        except ImportError:
            missing.append(name)
    if missing:
        raise RuntimeError(f"Missing required Python packages: {', '.join(missing)}")
    print("[PIPELINE] Environment check passed", flush=True)


def run_pytest():
    os.makedirs(VALIDATION_DIR, exist_ok=True)
    proc = _run([sys.executable, "-m", "pytest", "tests", "-q"], "pytest")
    with open(PYTEST_OUT, "w", encoding="utf-8") as f:
        f.write(proc.stdout)
    if proc.returncode != 0:
        raise RuntimeError("pytest failed; aborting before pilot/full sweep")
    return proc.stdout


def annotate_validation_report(pytest_output):
    if not os.path.exists(VALIDATION_JSON):
        return
    with open(VALIDATION_JSON, "r", encoding="utf-8") as f:
        report = json.load(f)
    report["pytest_output_file"] = os.path.relpath(PYTEST_OUT, ROOT_DIR)
    report["pytest_failures"] = 0
    report["pytest_summary"] = pytest_output.strip().splitlines()[-1] if pytest_output.strip() else ""
    with open(VALIDATION_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)


def main():
    os.makedirs(VALIDATION_DIR, exist_ok=True)
    environment_check()
    _run([sys.executable, "-m", "experiments.generate_paths"], "dataset preparation")
    testbed_data = _run(
        [sys.executable, "-m", "experiments.prepare_linux_testbed_dataset"],
        "Linux testbed dataset preparation",
    )
    if testbed_data.returncode != 0:
        raise RuntimeError("Linux testbed dataset preparation failed")
    pytest_output = run_pytest()
    pilot = _run([sys.executable, "-m", "experiments.run_pilot"], "pilot gate")
    annotate_validation_report(pytest_output)
    if pilot.returncode != 0:
        raise RuntimeError("Pilot gate failed; full sweep aborted")
    full = _run([sys.executable, "-m", "experiments.run_full"], "full sweep")
    if full.returncode != 0:
        raise RuntimeError("Full sweep failed")
    stats = _run([sys.executable, "-m", "experiments.analyze_results"], "statistical analysis")
    if stats.returncode != 0:
        raise RuntimeError("Statistical analysis failed")
    deadlines = _run([sys.executable, "-m", "experiments.analyze_deadline_sensitivity"], "deadline sensitivity")
    if deadlines.returncode != 0:
        raise RuntimeError("Deadline sensitivity analysis failed")
    figures = _run([sys.executable, "-m", "experiments.generate_figures"], "figure generation")
    if figures.returncode != 0:
        raise RuntimeError("Figure generation failed")
    manuscript = _run([sys.executable, "-m", "experiments.validate_manuscript"], "manuscript consistency")
    if manuscript.returncode != 0:
        raise RuntimeError("Manuscript validation failed")
    print("[PIPELINE] TRACE-FLIGHT pipeline complete", flush=True)


if __name__ == "__main__":
    main()

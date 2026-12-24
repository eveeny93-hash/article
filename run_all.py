#!/usr/bin/env python3
"""One-command runner for revision recalculation or full retraining."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
if not PYTHON.exists():
    PYTHON = Path(sys.executable)


def run(command: list[str]) -> None:
    print(">", " ".join(command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def revise() -> int:
    required = [
        ROOT / "data" / "cesnet-quic22_xs_n100000_seed42.parquet",
        ROOT / "data" / "cesnet-quic22_s_n1000000_seed42.parquet",
        ROOT / "data" / "cesnet-tls22_xs_n200000_seed42_perdate.parquet",
        ROOT / "data" / "cesnet-tls22_xs_n100000_seed42.parquet",
        ROOT / "results" / "run_cesnet-quic22",
        ROOT / "results" / "run_cesnet-tls22",
        ROOT / "results" / "run_cesnet-tls22-100k",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise SystemExit("Missing required inputs:\n" + "\n".join(missing))

    run([str(PYTHON), "-m", "pip", "check"])
    if not (ROOT / "results" / "independent_quic_s1m" / "probabilities").exists():
        run(
            [
                str(PYTHON),
                "compare_models.py",
                "--data",
                "data/cesnet-quic22_s_n1000000_seed42.parquet",
                "--positive-sweep",
                "google-www,google-services",
                "--windows",
                "10",
                "--main-window",
                "10",
                "--max-wait-ms",
                "500",
                "--c-fp",
                "20",
                "--c-fn",
                "1",
                "--train-sizes",
                "20000",
                "--full-models-size",
                "20000",
                "--seeds",
                "42,43,44",
                "--models",
                "rf,gb",
                "--bootstrap",
                "0",
                "--jobs",
                "1",
                "--calendar-group",
                "date",
                "--out",
                "results/independent_quic_s1m",
                "--save-probabilities",
            ]
        )
    run(
        [
            str(PYTHON),
            "experiments/independent_gain_recalc.py",
            "--data",
            "data/cesnet-quic22_xs_n100000_seed42.parquet",
            "--results",
            "results/run_cesnet-quic22",
            "--out",
            "results/independent_quic_100k",
        ]
    )
    run(
        [
            str(PYTHON),
            "experiments/independent_gain_recalc.py",
            "--data",
            "data/cesnet-tls22_xs_n200000_seed42_perdate.parquet",
            "--results",
            "results/run_cesnet-tls22",
            "--out",
            "results/independent_tls_200k",
        ]
    )
    run(
        [
            str(PYTHON),
            "experiments/independent_gain_recalc.py",
            "--data",
            "data/cesnet-tls22_xs_n100000_seed42.parquet",
            "--results",
            "results/run_cesnet-tls22-100k",
            "--out",
            "results/independent_tls_100k",
        ]
    )
    run(
        [
            str(PYTHON),
            "experiments/independent_gain_recalc.py",
            "--data",
            "data/cesnet-quic22_s_n1000000_seed42.parquet",
            "--results",
            "results/independent_quic_s1m",
            "--out",
            "results/independent_quic_s1m/recalc",
        ]
    )
    run([str(PYTHON), "experiments/tls_counter_audit.py"])
    if not (ROOT / "results" / "weekly_holdout" / "weekly_holdout.csv").exists():
        run([str(PYTHON), "experiments/weekly_holdout.py", "--out", "results/weekly_holdout"])
    run(
        [
            str(PYTHON),
            "experiments/build_submission_tables.py",
            "--quic-s1m",
            "results/independent_quic_s1m",
        ]
    )
    run(
        [
            str(PYTHON),
            "quic_google_www_correction.py",
            "results/independent_quic_s1m",
            "results/run_cesnet-quic22",
            "--out",
            "quic_google_www_correction.csv",
        ]
    )
    run(
        [
            str(PYTHON),
            "experiments/realized_cost_sensitivity.py",
            "--out",
            "cost_sensitivity_realized.csv",
        ]
    )
    run([str(PYTHON), "experiments/rebuild_article_figures.py"])
    run([str(PYTHON), "experiments/generate_final_documents.py"])
    run([str(PYTHON), "-m", "pytest", "-q"])
    checksums = {
        str(path.relative_to(ROOT)): sha256(path)
        for path in [
            ROOT / "data" / "cesnet-quic22_xs_n100000_seed42.parquet",
            ROOT / "data" / "cesnet-quic22_s_n1000000_seed42.parquet",
            ROOT / "data" / "cesnet-tls22_xs_n200000_seed42_perdate.parquet",
            ROOT / "data" / "cesnet-tls22_xs_n100000_seed42.parquet",
        ]
    }
    report = {
        "mode": "revise",
        "python": sys.version.split()[0],
        "input_checksums": checksums,
        "tls_100k_export_present": (ROOT / "data" / "cesnet-tls22_xs_n100000_seed42.parquet").exists(),
    }
    (ROOT / "reproducibility_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Revision pipeline finished", flush=True)
    return 0


def train(args: argparse.Namespace) -> int:
    datasets = (
        ["CESNET-TLS22", "CESNET-QUIC22"]
        if args.dataset == "both"
        else (["CESNET-TLS22"] if args.dataset == "TLS" else ["CESNET-QUIC22"])
    )
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        raise SystemExit("PowerShell is required on Windows")
    run([str(PYTHON), "-m", "pip", "check"])
    for dataset in datasets:
        run(
            [
                powershell,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(ROOT / "run_all.ps1"),
                "-Dataset",
                dataset,
                "-Size",
                "XS",
                "-Samples",
                str(args.samples),
                "-Seeds",
                args.seeds,
                "-TrainSizes",
                args.train_sizes,
                "-Jobs",
                str(args.jobs),
            ]
        )
    return revise()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("revise", "train"), default="revise")
    parser.add_argument("--dataset", choices=("TLS", "QUIC", "both"), default="both")
    parser.add_argument("--samples", type=int, default=100000)
    parser.add_argument("--seeds", default="42,43,44")
    parser.add_argument("--train-sizes", default="5000,10000,20000")
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    if args.mode == "train":
        return train(args)
    return revise()


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Assemble FINAL_SUBMISSION_PACKAGE.zip from verified revision artifacts."""

from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "FINAL_SUBMISSION_PACKAGE.zip"

INCLUDE_FILES = [
    "ARTICLE_FINAL.docx",
    "ARTICLE_FINAL.pdf",
    "REVIEWER_RESPONSE.docx",
    "REVISION_REPORT.md",
    "LEAKAGE_AUDIT.md",
    "REPRODUCIBILITY_REPORT.md",
    "DATASET_SETUP.md",
    "README.md",
    "table_1.csv",
    "table_2.csv",
    "table_3.csv",
    "quic_google_www_correction.csv",
    "tls_ack_sensitivity.csv",
    "cost_sensitivity_realized.csv",
    "run_all.py",
    "run_all.ps1",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-lock.txt",
    "compare_models.py",
    "prepare_cesnet.py",
    "quic_google_www_correction.py",
    "tls_ack_sensitivity.py",
    "make_tables.py",
    "reproducibility_report.json",
    "tables_manifest.json",
]

INCLUDE_DIRS = [
    "src",
    "experiments",
    "tests",
    "configs",
    "per_seed",
    "figures",
    "results/independent_quic_100k",
    "results/independent_tls_200k",
    "results/independent_tls_100k",
    "results/run_cesnet-tls22-100k",
    "results/tls_100k_original_comparison.csv",
    "data/cesnet-tls22_xs_n100000_seed42.parquet",
    "data/cesnet-tls22_xs_n100000_seed42_manifest.json",
    "results/independent_quic_s1m",
    "results/weekly_holdout",
    "results/run_cesnet-quic22",
    "results/run_cesnet-tls22",
    "results/run_cesnet-quic22-S-1m",
    "results/tls_old_vs_new_fraction.csv",
    "results/tls_counter_audit.json",
    "results/cost_sensitivity_realized_folds.csv",
    "results/pytest_report.txt",
]

SKIP_PARTS = {".venv", ".git", "__pycache__", "checkpoints"}


def should_skip(path: Path) -> bool:
    return any(part in SKIP_PARTS for part in path.parts)


def add_path(archive: zipfile.ZipFile, path: Path) -> None:
    if not path.exists() or should_skip(path):
        return
    if path.is_file():
        archive.write(path, path.relative_to(ROOT).as_posix())
        return
    for item in path.rglob("*"):
        if item.is_file() and not should_skip(item):
            archive.write(item, item.relative_to(ROOT).as_posix())


def main() -> int:
    missing = [name for name in INCLUDE_FILES if not (ROOT / name).exists()]
    if missing:
        raise SystemExit("Missing required files:\n" + "\n".join(missing))
    if OUT.exists():
        OUT.unlink()
    with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in INCLUDE_FILES:
            add_path(archive, ROOT / name)
        for name in INCLUDE_DIRS:
            add_path(archive, ROOT / name)
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

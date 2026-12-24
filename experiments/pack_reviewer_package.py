#!/usr/bin/env python3
"""Assemble REVIEWER_PACKAGE.zip with the article, source flows and verification files."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "REVIEWER_PACKAGE.zip"
CHECKSUMS = ROOT / "SHA256SUMS.txt"

ARTICLE_SOURCE = "ARTICLE_FINAL.docx"
ARTICLE_ARCHIVE_NAME = "Статья исправленная.docx"
ARTICLE_PDF_SOURCE = "ARTICLE_FINAL.pdf"
ARTICLE_PDF_ARCHIVE_NAME = "Статья исправленная.pdf"

INCLUDE_FILES = [
    ARTICLE_SOURCE,
    ARTICLE_PDF_SOURCE,
    "REVIEWER_RESPONSE.docx",
    "README_REVIEWER.md",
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
    "data/cesnet-quic22_xs_n100000_seed42.parquet",
    "data/cesnet-quic22_xs_n100000_seed42_manifest.json",
    "data/cesnet-quic22_s_n1000000_seed42.parquet",
    "data/cesnet-quic22_s_n1000000_seed42_manifest.json",
    "data/cesnet-tls22_xs_n200000_seed42_perdate.parquet",
    "data/cesnet-tls22_xs_n200000_seed42_perdate_manifest.json",
    "data/cesnet-tls22_xs_n100000_seed42.parquet",
    "data/cesnet-tls22_xs_n100000_seed42_manifest.json",
    "results/tls_100k_original_comparison.csv",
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


def iter_files() -> list[Path]:
    files: list[Path] = []
    for name in INCLUDE_FILES:
        path = ROOT / name
        if path.is_file() and not should_skip(path):
            files.append(path)
    for name in INCLUDE_DIRS:
        path = ROOT / name
        if path.is_file() and not should_skip(path):
            files.append(path)
            continue
        if not path.exists():
            continue
        for item in path.rglob("*"):
            if item.is_file() and not should_skip(item):
                files.append(item)
    unique = []
    seen = set()
    for path in files:
        key = path.resolve()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def archive_name(path: Path) -> str:
    relative = path.relative_to(ROOT).as_posix()
    if relative == ARTICLE_SOURCE:
        return ARTICLE_ARCHIVE_NAME
    if relative == ARTICLE_PDF_SOURCE:
        return ARTICLE_PDF_ARCHIVE_NAME
    return relative


def main() -> int:
    missing = [name for name in INCLUDE_FILES if not (ROOT / name).exists()]
    if missing:
        raise SystemExit("Missing required files:\n" + "\n".join(missing))
    files = iter_files()
    lines = [f"{sha256(path)}  {archive_name(path)}" for path in files]
    CHECKSUMS.write_text("\n".join(lines) + "\n", encoding="utf-8")
    files.append(CHECKSUMS)
    if OUT.exists():
        OUT.unlink()
    with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, archive_name(path))
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes, {len(files)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

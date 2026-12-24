#!/usr/bin/env python3
"""Build tables 1-3 and per-seed exports from experiment outputs only."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


ENSEMBLES = ("Random Forest", "Градиентный бустинг")


def load_all_results(directory: Path) -> pd.DataFrame:
    frames = []
    for path in sorted(directory.rglob("all_results.csv")):
        frame = pd.read_csv(path)
        frame["source"] = str(path.parent.relative_to(directory))
        frames.append(frame)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def table_1_classification(
    quic_100k: pd.DataFrame, tls_200k: pd.DataFrame, tls_100k: pd.DataFrame | None = None
) -> pd.DataFrame:
    rows = []
    specs = [
        ("CESNET-QUIC22 XS", quic_100k, 100000),
        ("CESNET-TLS22 200k per-date", tls_200k, 200000),
    ]
    if tls_100k is not None and not tls_100k.empty:
        specs.append(("CESNET-TLS22 100k row-order", tls_100k, 100000))
    for dataset, frame, n_total in specs:
        if frame.empty:
            continue
        part = frame[(frame["n_pkts"] == 10) & (frame["max_train"] == 20000)]
        keys = ["positive_labels", "model"]
        grouped = part.groupby(keys, as_index=False).agg(
            n_seeds=("seed", "nunique"),
            n_folds=("fold", "nunique"),
            pr_auc_mean=("pr_auc", "mean"),
            pr_auc_sd=("pr_auc", "std"),
            f1_mean=("f1", "mean"),
            f1_sd=("f1", "std"),
            ece_mean=("ece", "mean"),
            brier_mean=("brier", "mean"),
        )
        grouped.insert(0, "dataset", dataset)
        grouped.insert(1, "n_total", n_total)
        rows.append(grouped)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def table_2_from_independent(path: Path, dataset: str, rho_status: str) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(path)
    frame = frame[frame["max_train"] == 20000].copy()
    frame.insert(0, "dataset", dataset)
    frame["rho_status"] = rho_status
    return frame[
        [
            "dataset",
            "positive_labels",
            "model",
            "rho_status",
            "n_seeds",
            "gain_mean_rho_percent",
            "gain_mean_rho_sd",
            "gain_realized_percent",
            "gain_realized_sd",
            "rho_mean_blocked_positive",
            "pr_auc_mean",
            "pr_auc_sd",
        ]
    ]


def table_2_gains(quic_100k: pd.DataFrame, tls_200k: pd.DataFrame, quic_s1m: pd.DataFrame) -> pd.DataFrame:
    frames = []
    specs = [
        ("CESNET-QUIC22 XS 100k", quic_100k, "packet-share consistent for QUIC"),
        ("CESNET-TLS22 200k", tls_200k, "TLS mixed-counter scenario, not useful bytes"),
        ("CESNET-QUIC22 S 1m", quic_s1m, "packet-share consistent for QUIC"),
    ]
    for dataset, frame, rho_status in specs:
        if frame.empty:
            continue
        part = frame[
            (frame["n_pkts"] == 10)
            & (frame["max_train"] == 20000)
            & (frame["model"].isin(ENSEMBLES))
        ].copy()
        part["gain_realized_percent"] = (
            (part["cost_pass_all"] - part["cost_block_theory_realized"]) / part["cost_pass_all"] * 100.0
            if "cost_block_theory_realized" in part.columns
            else (part["cost_pass_all"] - part["cost_block_theory"]) / part["cost_pass_all"] * 100.0
        )
        part["gain_mean_rho_percent"] = (
            (part["cost_pass_all"] - part["cost_block_theory"]) / part["cost_pass_all"] * 100.0
        )
        pooled = []
        for (positive, model, seed), group in part.groupby(["positive_labels", "model", "seed"]):
            pass_all = float(group["cost_pass_all"].sum())
            pooled.append(
                {
                    "dataset": dataset,
                    "positive_labels": positive,
                    "model": model,
                    "seed": int(seed),
                    "n_folds": int(group["fold"].nunique()),
                    "cost_pass_all": pass_all,
                    "cost_mean_rho": float(group["cost_block_theory"].sum()),
                    "cost_realized": float(
                        group["cost_block_theory_realized"].sum()
                        if "cost_block_theory_realized" in group
                        else group["cost_block_theory"].sum()
                    ),
                    "gain_mean_rho_percent": 100.0
                    * (pass_all - float(group["cost_block_theory"].sum()))
                    / pass_all,
                    "gain_realized_percent": 100.0
                    * (
                        pass_all
                        - float(
                            group["cost_block_theory_realized"].sum()
                            if "cost_block_theory_realized" in group
                            else group["cost_block_theory"].sum()
                        )
                    )
                    / pass_all,
                    "rho_avg": float(group["rho_avg"].mean()),
                    "rho_status": rho_status,
                }
            )
        seed_table = pd.DataFrame(pooled)
        summary = seed_table.groupby(["dataset", "positive_labels", "model", "rho_status"], as_index=False).agg(
            n_seeds=("seed", "nunique"),
            gain_mean_rho_percent=("gain_mean_rho_percent", "mean"),
            gain_mean_rho_sd=("gain_mean_rho_percent", "std"),
            gain_realized_percent=("gain_realized_percent", "mean"),
            gain_realized_sd=("gain_realized_percent", "std"),
            rho_avg=("rho_avg", "mean"),
        )
        frames.append(summary)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def table_3_weekly(weekly_csv: Path) -> pd.DataFrame:
    if not weekly_csv.exists():
        return pd.DataFrame()
    frame = pd.read_csv(weekly_csv)
    return frame.groupby(["positive_labels", "train_week", "test_week", "window", "model"], as_index=False).agg(
        n_seeds=("seed", "nunique"),
        n_test=("n_test", "mean"),
        pos_test=("pos_test", "mean"),
        pr_auc_mean=("pr_auc", "mean"),
        pr_auc_sd=("pr_auc", "std"),
        gain_mean_rho_percent=("gain_mean_rho_percent", "mean"),
        gain_mean_rho_sd=("gain_mean_rho_percent", "std"),
        gain_realized_mixed_counters_percent=("gain_realized_mixed_counters_percent", "mean"),
        gain_realized_mixed_counters_sd=("gain_realized_mixed_counters_percent", "std"),
        rho_avg_packet_share=("rho_avg_packet_share", "mean"),
        tau_theory=("tau_theory", "mean"),
    )


def export_per_seed(frame: pd.DataFrame, out_dir: Path, prefix: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if frame.empty:
        return
    part = frame[(frame["n_pkts"] == 10) & (frame["max_train"] == 20000)]
    for (positive, model, seed), group in part.groupby(["positive_labels", "model", "seed"]):
        name = f"{prefix}_{positive}_{str(model).replace(' ', '_')}_seed{int(seed)}.csv"
        group.to_csv(out_dir / name, index=False)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quic-100k", default="results/run_cesnet-quic22")
    parser.add_argument("--tls-200k", default="results/run_cesnet-tls22")
    parser.add_argument("--tls-100k", default="results/run_cesnet-tls22-100k")
    parser.add_argument("--quic-s1m", default="results/run_cesnet-quic22-S-1m")
    parser.add_argument("--weekly", default="results/weekly_holdout/weekly_holdout.csv")
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    out = Path(args.out)
    quic_100k = load_all_results(Path(args.quic_100k))
    tls_200k = load_all_results(Path(args.tls_200k))
    tls_100k_dir = Path(args.tls_100k)
    tls_100k = load_all_results(tls_100k_dir) if tls_100k_dir.exists() else pd.DataFrame()
    quic_s1m = load_all_results(Path(args.quic_s1m))
    table1 = table_1_classification(quic_100k, tls_200k, tls_100k)
    independent_tables = [
        table_2_from_independent(
            Path("results/independent_quic_100k/summary_independent.csv"),
            "CESNET-QUIC22 XS 100k",
            "packet-share consistent for QUIC",
        ),
        table_2_from_independent(
            Path("results/independent_tls_100k/summary_independent.csv"),
            "CESNET-TLS22 100k",
            "TLS mixed-counter scenario, not useful bytes",
        ),
        table_2_from_independent(
            Path("results/independent_tls_200k/summary_independent.csv"),
            "CESNET-TLS22 200k",
            "TLS mixed-counter scenario, not useful bytes",
        ),
        table_2_from_independent(
            Path("results/independent_quic_s1m/recalc/summary_independent.csv"),
            "CESNET-QUIC22 S 1m",
            "packet-share consistent for QUIC",
        ),
    ]
    table2 = pd.concat([frame for frame in independent_tables if not frame.empty], ignore_index=True)
    if table2.empty:
        table2 = table_2_gains(quic_100k, tls_200k, quic_s1m)
    table3 = table_3_weekly(Path(args.weekly))
    if table1.empty or table2.empty:
        raise SystemExit("tables 1-2 require all_results.csv from the available runs")
    table1.to_csv(out / "table_1.csv", index=False)
    table2.to_csv(out / "table_2.csv", index=False)
    if table3.empty:
        raise SystemExit("table 3 requires weekly_holdout.csv generated by experiments/weekly_holdout.py")
    table3.to_csv(out / "table_3.csv", index=False)
    per_seed = out / "per_seed"
    export_per_seed(quic_100k, per_seed, "quic100k")
    export_per_seed(tls_200k, per_seed, "tls200k")
    export_per_seed(tls_100k, per_seed, "tls100k")
    export_per_seed(quic_s1m, per_seed, "quics1m")
    weekly = pd.read_csv(args.weekly)
    weekly.to_csv(per_seed / "weekly_holdout_all_seeds.csv", index=False)
    meta = {
        "table_1_rows": int(len(table1)),
        "table_2_rows": int(len(table2)),
        "table_3_rows": int(len(table3)),
        "sources": {
            "quic_100k": args.quic_100k,
            "tls_200k": args.tls_200k,
            "tls_100k": args.tls_100k,
            "quic_s1m": args.quic_s1m,
            "weekly": args.weekly,
        },
    }
    (out / "tables_manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(table1.to_string(index=False))
    print(table2.to_string(index=False))
    print(table3.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

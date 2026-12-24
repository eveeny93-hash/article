#!/usr/bin/env python3
"""Recompute cost-ratio sensitivity with per-flow transmitted share.

The archived cost_sensitivity.csv selected and scored tau* with mean rho.
This script keeps the theoretical threshold tau(q_avg) and evaluates every
test flow with its own packet share. TLS shares remain mixed-counter scenarios.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.independent_gain_recalc import iter_probability_files, load_source
from src.cost_model import (
    calculate_blocking_cost,
    calculate_economic_gain,
    calculate_pass_cost,
    estimate_transmitted_fraction,
    mean_rho_blocking_cost,
)

ENSEMBLES = ("Random Forest", "Градиентный бустинг")
RATIOS = (5.0, 10.0, 20.0, 50.0, 100.0)


def load_rho_avg(results_dir: Path) -> pd.DataFrame:
    frames = []
    for path in sorted(results_dir.rglob("all_results.csv")):
        frame = pd.read_csv(path)
        frames.append(
            frame[
                [
                    "positive_labels",
                    "model",
                    "fold",
                    "seed",
                    "n_pkts",
                    "max_train",
                    "rho_avg",
                ]
            ]
        )
    if not frames:
        raise SystemExit(f"no all_results.csv in {results_dir}")
    return pd.concat(frames, ignore_index=True).drop_duplicates()


def realized_q(merged: pd.DataFrame) -> np.ndarray:
    total = merged["total_packets"].to_numpy(float)
    observed = merged["packet_count"].to_numpy(float)
    valid = total > 0
    if np.any((observed > total) & valid):
        raise ValueError("observed packets exceed total packets")
    q = np.zeros(len(merged), dtype=float)
    q[valid] = estimate_transmitted_fraction(observed[valid], total[valid])
    return q


def evaluate_run(
    data_path: Path,
    results_dir: Path,
    dataset: str,
    rho_status: str,
    n_pkts: int = 10,
    max_wait_ms: float = 500.0,
    c_fn: float = 1.0,
) -> pd.DataFrame:
    source = load_source(data_path, n_pkts, max_wait_ms)
    rho_table = load_rho_avg(results_dir)
    rows = []
    for path in iter_probability_files(results_dir):
        prob = pd.read_parquet(path)
        if int(prob["n_pkts"].iloc[0]) != n_pkts:
            continue
        if str(prob["model"].iloc[0]) not in ENSEMBLES:
            continue
        if int(prob["max_train"].iloc[0]) != 20000:
            continue
        merged = prob.merge(source, left_on="test_row", right_on="row", how="left", validate="one_to_one")
        q = realized_q(merged)
        y = merged["y"].to_numpy(int)
        p = merged["p"].to_numpy(float)
        key = {
            "positive_labels": str(prob["positive_labels"].iloc[0]),
            "model": str(prob["model"].iloc[0]),
            "fold": int(prob["fold"].iloc[0]),
            "seed": int(prob["seed"].iloc[0]),
            "n_pkts": int(prob["n_pkts"].iloc[0]),
            "max_train": int(prob["max_train"].iloc[0]),
        }
        match = rho_table
        for column, value in key.items():
            match = match[match[column] == value]
        if match.empty:
            raise RuntimeError(f"rho_avg not found for {key} in {results_dir}")
        rho_avg = float(match["rho_avg"].iloc[0])
        for ratio in RATIOS:
            c_fp = ratio * c_fn
            tau = c_fp / (c_fp + c_fn * (1.0 - rho_avg))
            pred = (p >= tau).astype(int)
            pass_cost = calculate_pass_cost(y, c_fn=c_fn)
            realized = calculate_blocking_cost(y, pred, q, c_fp=c_fp, c_fn=c_fn)
            mean_cost = mean_rho_blocking_cost(y, pred, rho_avg, c_fp=c_fp, c_fn=c_fn)
            rows.append(
                {
                    "dataset": dataset,
                    "rho_status": rho_status,
                    **key,
                    "cost_ratio_fp_fn": ratio,
                    "rho_avg": rho_avg,
                    "tau_theory": tau,
                    "cost_pass_all": float(pass_cost.sum()),
                    "cost_mean_rho": float(mean_cost.sum()),
                    "cost_realized": float(realized.sum()),
                    "gain_mean_rho_percent": calculate_economic_gain(pass_cost, mean_cost),
                    "gain_realized_percent": calculate_economic_gain(pass_cost, realized),
                }
            )
    return pd.DataFrame(rows)


def summarize(frame: pd.DataFrame) -> pd.DataFrame:
    pooled = []
    keys = ["dataset", "rho_status", "positive_labels", "model", "n_pkts", "max_train", "seed", "cost_ratio_fp_fn"]
    for key, group in frame.groupby(keys, dropna=False):
        record = dict(zip(keys, key if isinstance(key, tuple) else (key,)))
        pass_all = float(group["cost_pass_all"].sum())
        record.update(
            n_folds=int(group["fold"].nunique()),
            gain_mean_rho_percent=100.0 * (pass_all - float(group["cost_mean_rho"].sum())) / pass_all,
            gain_realized_percent=100.0 * (pass_all - float(group["cost_realized"].sum())) / pass_all,
        )
        pooled.append(record)
    seed_table = pd.DataFrame(pooled)
    return seed_table.groupby(
        ["dataset", "rho_status", "positive_labels", "model", "cost_ratio_fp_fn"], as_index=False
    ).agg(
        n_seeds=("seed", "nunique"),
        gain_mean_rho_percent=("gain_mean_rho_percent", "mean"),
        gain_mean_rho_sd=("gain_mean_rho_percent", "std"),
        gain_realized_percent=("gain_realized_percent", "mean"),
        gain_realized_sd=("gain_realized_percent", "std"),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="cost_sensitivity_realized.csv")
    args = parser.parse_args()
    specs = [
        (
            ROOT / "data" / "cesnet-quic22_xs_n100000_seed42.parquet",
            ROOT / "results" / "run_cesnet-quic22",
            "CESNET-QUIC22 XS 100k",
            "packet-share consistent for QUIC",
        ),
        (
            ROOT / "data" / "cesnet-tls22_xs_n200000_seed42_perdate.parquet",
            ROOT / "results" / "run_cesnet-tls22",
            "CESNET-TLS22 200k",
            "TLS mixed-counter scenario, not useful bytes",
        ),
        (
            ROOT / "data" / "cesnet-tls22_xs_n100000_seed42.parquet",
            ROOT / "results" / "run_cesnet-tls22-100k",
            "CESNET-TLS22 100k",
            "TLS mixed-counter scenario, not useful bytes",
        ),
        (
            ROOT / "data" / "cesnet-quic22_s_n1000000_seed42.parquet",
            ROOT / "results" / "independent_quic_s1m",
            "CESNET-QUIC22 S 1m",
            "packet-share consistent for QUIC",
        ),
    ]
    frames = []
    fold_frames = []
    for data_path, results_dir, dataset, rho_status in specs:
        if not data_path.exists() or not results_dir.exists():
            raise SystemExit(f"missing inputs for {dataset}")
        fold = evaluate_run(data_path, results_dir, dataset, rho_status)
        fold_frames.append(fold)
        frames.append(summarize(fold))
        print(dataset, "folds", len(fold), flush=True)
    summary = pd.concat(frames, ignore_index=True)
    out = Path(args.out)
    summary.to_csv(out, index=False)
    detail = ROOT / "results" / "cost_sensitivity_realized_folds.csv"
    pd.concat(fold_frames, ignore_index=True).to_csv(detail, index=False)
    print(summary.to_string(index=False))
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

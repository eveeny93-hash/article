#!/usr/bin/env python3
"""Rebuild economic gain from saved per-flow probabilities and source parquet.

This script does not read gain columns from all_results.csv. Predictions are
taken from probability parquet files; q is recomputed from the source flows.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.cost_model import (
    calculate_blocking_cost,
    calculate_economic_gain,
    calculate_pass_cost,
    estimate_transmitted_fraction,
    mean_rho_blocking_cost,
)


ENSEMBLES = ("Random Forest", "Градиентный бустинг")


def window_observed_packets(sizes: np.ndarray, iats: np.ndarray, n_pkts: int, max_wait_ms: float):
    k = min(n_pkts, sizes.shape[1])
    sizes = sizes[:, :k]
    iats = iats[:, :k]
    elapsed = np.cumsum(iats, axis=1)
    present = sizes != 0
    if max_wait_ms is not None:
        present &= elapsed <= max_wait_ms
    present = np.cumprod(present, axis=1).astype(bool)
    packet_count = present.sum(axis=1).astype(float)
    payload_bytes = np.where(present, np.abs(sizes), 0.0).sum(axis=1)
    return packet_count, payload_bytes


def load_source(path: Path, n_pkts: int, max_wait_ms: float) -> pd.DataFrame:
    frame = pd.read_parquet(path).sort_values("start_time", kind="stable").reset_index(drop=True)
    size_cols = [f"size_{i}" for i in range(1, 31)]
    iat_cols = [f"iat_{i}" for i in range(1, 31)]
    sizes = np.nan_to_num(frame[size_cols].to_numpy(float))
    iats = np.nan_to_num(frame[iat_cols].to_numpy(float))
    packet_count, payload_bytes = window_observed_packets(sizes, iats, n_pkts, max_wait_ms)
    ppi_len = (sizes != 0).sum(axis=1).astype(float)
    total_packets = pd.to_numeric(frame["flow_total_packets"], errors="coerce").fillna(0).to_numpy(float)
    inconsistent = (total_packets > 0) & (packet_count > total_packets)
    out = pd.DataFrame(
        {
            "row": np.arange(len(frame), dtype=np.int64),
            "label": frame["label"].astype(str),
            "packet_count": packet_count,
            "payload_bytes": payload_bytes,
            "ppi_len": ppi_len,
            "total_packets": total_packets,
            "inconsistent_counters": inconsistent.astype(int),
        }
    )
    if "flow_total_bytes" in frame.columns:
        out["total_bytes"] = pd.to_numeric(frame["flow_total_bytes"], errors="coerce")
    return out


def iter_probability_files(results_dir: Path):
    for path in sorted((results_dir / "probabilities").glob("*.parquet")):
        if path.name.endswith("_threshold.parquet"):
            continue
        yield path


def recalc_one(prob: pd.DataFrame, source: pd.DataFrame, c_fp: float, c_fn: float) -> dict:
    merged = prob.merge(source, left_on="test_row", right_on="row", how="left", validate="one_to_one")
    if merged["packet_count"].isna().any():
        raise RuntimeError("probability rows do not match source parquet rows")
    y = merged["y"].to_numpy(int)
    p = merged["p"].to_numpy(float)
    tau = float(merged["tau_theory"].iloc[0])
    pred = (p >= tau).astype(int)
    total = merged["total_packets"].to_numpy(float)
    observed = merged["packet_count"].to_numpy(float)
    valid = total > 0
    q = np.zeros(len(merged), dtype=float)
    n_inconsistent = int(((observed > total) & valid).sum())
    if n_inconsistent:
        raise ValueError(
            f"{n_inconsistent} test flows have observed packets > total packets; counters are inconsistent"
        )
    q[valid] = estimate_transmitted_fraction(observed[valid], total[valid])
    rho_avg = float(q[y == 1].mean()) if np.any(y == 1) else 0.0
    pass_cost = calculate_pass_cost(y, c_fn=c_fn)
    realized = calculate_blocking_cost(y, pred, q, c_fp=c_fp, c_fn=c_fn)
    mean_cost = mean_rho_blocking_cost(y, pred, rho_avg, c_fp=c_fp, c_fn=c_fn)
    blocked_pos = (pred == 1) & (y == 1)
    return {
        "n_test": int(len(merged)),
        "n_inconsistent_counters": n_inconsistent,
        "pos_test": int(y.sum()),
        "tau_theory": tau,
        "tp": int(((pred == 1) & (y == 1)).sum()),
        "fp": int(((pred == 1) & (y == 0)).sum()),
        "fn": int(((pred == 0) & (y == 1)).sum()),
        "rho_mean_positive": rho_avg,
        "rho_mean_blocked_positive": float(q[blocked_pos].mean()) if blocked_pos.any() else float("nan"),
        "rho_p10_blocked_positive": float(np.quantile(q[blocked_pos], 0.10)) if blocked_pos.any() else float("nan"),
        "rho_p90_blocked_positive": float(np.quantile(q[blocked_pos], 0.90)) if blocked_pos.any() else float("nan"),
        "cost_pass_all": float(pass_cost.sum()),
        "cost_mean_rho": float(mean_cost.sum()),
        "cost_realized": float(realized.sum()),
        "gain_mean_rho_percent": calculate_economic_gain(pass_cost, mean_cost),
        "gain_realized_percent": calculate_economic_gain(pass_cost, realized),
        "pr_auc": float(__import__("sklearn.metrics", fromlist=["average_precision_score"]).average_precision_score(y, p)),
    }


def pool_folds(rows: pd.DataFrame) -> pd.DataFrame:
    keys = ["positive_labels", "model", "n_pkts", "max_train", "seed"]
    pooled = []
    for key, group in rows.groupby(keys, dropna=False):
        record = dict(zip(keys, key if isinstance(key, tuple) else (key,)))
        pass_all = float(group["cost_pass_all"].sum())
        record.update(
            n_folds=int(group["fold"].nunique()),
            cost_pass_all=pass_all,
            cost_mean_rho=float(group["cost_mean_rho"].sum()),
            cost_realized=float(group["cost_realized"].sum()),
            gain_mean_rho_percent=(pass_all - float(group["cost_mean_rho"].sum())) / pass_all * 100.0
            if pass_all
            else float("nan"),
            gain_realized_percent=(pass_all - float(group["cost_realized"].sum())) / pass_all * 100.0
            if pass_all
            else float("nan"),
            rho_mean_blocked_positive=float(group["rho_mean_blocked_positive"].mean()),
            pr_auc_mean=float(group["pr_auc"].mean()),
        )
        pooled.append(record)
    return pd.DataFrame(pooled)


def summarize_seeds(pooled: pd.DataFrame) -> pd.DataFrame:
    keys = ["positive_labels", "model", "n_pkts", "max_train"]
    return pooled.groupby(keys, as_index=False).agg(
        n_seeds=("seed", "nunique"),
        gain_mean_rho_percent=("gain_mean_rho_percent", "mean"),
        gain_mean_rho_sd=("gain_mean_rho_percent", "std"),
        gain_realized_percent=("gain_realized_percent", "mean"),
        gain_realized_sd=("gain_realized_percent", "std"),
        rho_mean_blocked_positive=("rho_mean_blocked_positive", "mean"),
        pr_auc_mean=("pr_auc_mean", "mean"),
        pr_auc_sd=("pr_auc_mean", "std"),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--results", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--n-pkts", type=int, default=10)
    parser.add_argument("--max-wait-ms", type=float, default=500.0)
    parser.add_argument("--c-fp", type=float, default=20.0)
    parser.add_argument("--c-fn", type=float, default=1.0)
    args = parser.parse_args()

    source = load_source(Path(args.data), args.n_pkts, args.max_wait_ms)
    rows = []
    for path in iter_probability_files(Path(args.results)):
        prob = pd.read_parquet(path)
        if int(prob["n_pkts"].iloc[0]) != args.n_pkts:
            continue
        if str(prob["model"].iloc[0]) not in ENSEMBLES:
            continue
        metrics = recalc_one(prob, source, args.c_fp, args.c_fn)
        metrics.update(
            positive_labels=str(prob["positive_labels"].iloc[0]),
            model=str(prob["model"].iloc[0]),
            n_pkts=int(prob["n_pkts"].iloc[0]),
            seed=int(prob["seed"].iloc[0]),
            max_train=int(prob["max_train"].iloc[0]),
            fold=int(prob["fold"].iloc[0]),
            probability_file=path.name,
        )
        rows.append(metrics)
    if not rows:
        raise SystemExit(f"no ensemble probability files in {args.results}")
    fold_table = pd.DataFrame(rows)
    pooled = pool_folds(fold_table)
    summary = summarize_seeds(pooled)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    fold_table.to_csv(out / "per_fold_independent.csv", index=False)
    pooled.to_csv(out / "per_seed_independent.csv", index=False)
    summary.to_csv(out / "summary_independent.csv", index=False)
    payload = {
        "data": str(Path(args.data).resolve()),
        "results": str(Path(args.results).resolve()),
        "n_probability_files": int(len(fold_table)),
        "summary": summary.to_dict(orient="records"),
    }
    (out / "independent_recalc.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(summary.to_string(index=False))
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

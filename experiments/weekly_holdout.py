#!/usr/bin/env python3
"""Strict TLS week-to-week holdout: train on W-2021-40, test on W-2021-41."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

from compare_models import load, models, raw_score, select_candidate, window_features
from src.cost_model import (
    calculate_blocking_cost,
    calculate_economic_gain,
    calculate_pass_cost,
    estimate_transmitted_fraction,
    mean_rho_blocking_cost,
)


W40 = {f"202110{day:02d}" for day in range(4, 11)}
W41 = {f"202110{day:02d}" for day in range(11, 18)}


def split_week_indices(dates: np.ndarray):
    week40 = np.flatnonzero(np.isin(dates, list(W40)))
    week41 = np.flatnonzero(np.isin(dates, list(W41)))
    if len(week40) == 0 or len(week41) == 0:
        raise SystemExit("TLS parquet does not contain both W-2021-40 and W-2021-41 dates")
    n = len(week40)
    cuts = [0, int(n * 0.70), int(n * 0.80), int(n * 0.90), n]
    parts = {
        "train": week40[cuts[0] : cuts[1]],
        "tune": week40[cuts[1] : cuts[2]],
        "calibration": week40[cuts[2] : cuts[3]],
        "threshold": week40[cuts[3] : cuts[4]],
        "test": week41,
    }
    return parts


def run_one(X, y, packet_count, total_packets, parts, model_name, seed, max_train, c_fp, c_fn):
    train_idx = parts["train"]
    if len(train_idx) > max_train:
        chosen = np.random.default_rng(seed).choice(len(train_idx), max_train, replace=False)
        fit_idx = train_idx[chosen]
    else:
        fit_idx = train_idx
    candidate_idx = fit_idx
    model, _ = select_candidate(
        model_name,
        X[candidate_idx],
        y[candidate_idx],
        X[parts["tune"]],
        y[parts["tune"]],
        seed=seed,
        n_jobs=1,
    )
    model.fit(X[fit_idx], y[fit_idx])
    calibrator = IsotonicRegression(out_of_bounds="clip").fit(
        raw_score(model, X[parts["calibration"]]), y[parts["calibration"]]
    )
    p_threshold = calibrator.predict(raw_score(model, X[parts["threshold"]]))
    p_test = calibrator.predict(raw_score(model, X[parts["test"]]))
    y_test = y[parts["test"]]
    rho_fit = estimate_transmitted_fraction(
        np.minimum(packet_count[fit_idx], np.maximum(total_packets[fit_idx], 1.0)),
        np.maximum(total_packets[fit_idx], 1.0),
    )
    # TLS mixed counters: keep the numerical packet-share only as a scenario value.
    rho_avg = float(rho_fit[y[fit_idx] == 1].mean()) if np.any(y[fit_idx] == 1) else 0.0
    tau = c_fp / (c_fp + c_fn * (1.0 - rho_avg))
    pred = (p_test >= tau).astype(int)
    total_test = np.maximum(total_packets[parts["test"]], 1.0)
    observed_test = np.minimum(packet_count[parts["test"]], total_test)
    q = estimate_transmitted_fraction(observed_test, total_test)
    pass_cost = calculate_pass_cost(y_test, c_fn=c_fn)
    realized = calculate_blocking_cost(y_test, pred, q, c_fp=c_fp, c_fn=c_fn)
    mean_cost = mean_rho_blocking_cost(y_test, pred, rho_avg, c_fp=c_fp, c_fn=c_fn)
    from sklearn.metrics import average_precision_score

    return {
        "n_train": int(len(fit_idx)),
        "n_test": int(len(y_test)),
        "pos_test": int(y_test.sum()),
        "rho_avg_packet_share": rho_avg,
        "tau_theory": float(tau),
        "pr_auc": float(average_precision_score(y_test, p_test)),
        "cost_pass_all": float(pass_cost.sum()),
        "cost_mean_rho": float(mean_cost.sum()),
        "cost_realized_mixed_counters": float(realized.sum()),
        "gain_mean_rho_percent": calculate_economic_gain(pass_cost, mean_cost),
        "gain_realized_mixed_counters_percent": calculate_economic_gain(pass_cost, realized),
        "p_test": p_test,
        "y_test": y_test,
        "q_test": q,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/cesnet-tls22_xs_n200000_seed42_perdate.parquet")
    parser.add_argument("--out", default="results/weekly_holdout")
    parser.add_argument("--seeds", default="42,43,44,45,46")
    parser.add_argument("--max-train", type=int, default=30000)
    parser.add_argument("--n-pkts", type=int, default=10)
    parser.add_argument("--max-wait-ms", type=float, default=500.0)
    parser.add_argument("--c-fp", type=float, default=20.0)
    parser.add_argument("--c-fn", type=float, default=1.0)
    parser.add_argument("--positives", default="google-www,office-365")
    args = parser.parse_args()

    ns = SimpleNamespace(synthetic=False, data=args.data, calendar_group="date")
    loaded = load(ns)
    S, D, labels, total_packets = loaded[0], loaded[1], loaded[2], loaded[3]
    frame = pd.read_parquet(args.data).sort_values("start_time", kind="stable").reset_index(drop=True)
    dates = frame["date"].astype(str).to_numpy()
    parts = split_week_indices(dates)
    X, _, packet_count = window_features(S, D, args.n_pkts, args.max_wait_ms)
    seeds = [int(v) for v in args.seeds.split(",") if v.strip()]
    rows = []
    per_seed_dir = Path(args.out) / "per_seed"
    per_seed_dir.mkdir(parents=True, exist_ok=True)
    for positive in [v.strip() for v in args.positives.split(",") if v.strip()]:
        y = np.isin(labels, [positive]).astype(int)
        for seed in seeds:
            for alias, model_name in (("rf", "Random Forest"), ("gb", "Градиентный бустинг")):
                result = run_one(
                    X,
                    y,
                    packet_count,
                    total_packets,
                    parts,
                    model_name,
                    seed,
                    args.max_train,
                    args.c_fp,
                    args.c_fn,
                )
                record = {
                    "positive_labels": positive,
                    "train_week": "2021-W40",
                    "test_week": "2021-W41",
                    "window": args.n_pkts,
                    "model": model_name,
                    "seed": seed,
                    "max_train": args.max_train,
                    **{k: v for k, v in result.items() if k not in {"p_test", "y_test", "q_test"}},
                    "rho_limitation": "TLS packet-share uses PPI payload packets over PACKETS including ACK",
                }
                rows.append(record)
                seed_path = per_seed_dir / f"{positive}_{model_name.replace(' ', '_')}_seed{seed}.csv"
                pd.DataFrame([record]).to_csv(seed_path, index=False)
                np.savez(
                    per_seed_dir / f"{positive}_{alias}_seed{seed}_pred.npz",
                    y=result["y_test"],
                    p=result["p_test"],
                    q=result["q_test"],
                )
                print(
                    f"{positive} {model_name} seed={seed} PR-AUC={record['pr_auc']:.4f} "
                    f"gain_mixed={record['gain_realized_mixed_counters_percent']:.2f}",
                    flush=True,
                )
    table = pd.DataFrame(rows)
    out = Path(args.out)
    table.to_csv(out / "weekly_holdout.csv", index=False)
    summary = (
        table.groupby(["positive_labels", "model"], as_index=False)
        .agg(
            n_seeds=("seed", "nunique"),
            n_test=("n_test", "mean"),
            pos_test=("pos_test", "mean"),
            pr_auc_mean=("pr_auc", "mean"),
            pr_auc_sd=("pr_auc", "std"),
            gain_mean_rho_percent=("gain_mean_rho_percent", "mean"),
            gain_mean_rho_sd=("gain_mean_rho_percent", "std"),
            gain_realized_mixed_counters_percent=("gain_realized_mixed_counters_percent", "mean"),
            gain_realized_mixed_counters_sd=("gain_realized_mixed_counters_percent", "std"),
        )
    )
    summary.to_csv(out / "weekly_holdout_summary.csv", index=False)
    meta = {
        "train_dates": sorted(W40),
        "test_dates": sorted(W41),
        "n_train_week": int(len(parts["train"]) + len(parts["tune"]) + len(parts["calibration"]) + len(parts["threshold"])),
        "n_test_week": int(len(parts["test"])),
        "max_train": args.max_train,
        "seeds": seeds,
        "tls_rho_status": "scenario_mixed_counters",
    }
    (out / "weekly_holdout_config.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

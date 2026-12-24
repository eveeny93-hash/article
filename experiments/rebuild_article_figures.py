#!/usr/bin/env python3
"""Rebuild article figures at 300 dpi from saved probabilities and reliability bins."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.independent_gain_recalc import iter_probability_files, load_source
from src.cost_model import calculate_blocking_cost, calculate_pass_cost, estimate_transmitted_fraction

OUT = ROOT / "figures"
ENSEMBLES = ("Random Forest", "Градиентный бустинг")


def realized_curve(data_path: Path, results_dir: Path, positive: str) -> pd.DataFrame:
    source = load_source(data_path, 10, 500.0)
    rows = []
    thresholds = np.round(np.linspace(0.0, 1.0, 51), 4)
    for path in iter_probability_files(results_dir):
        prob = pd.read_parquet(path)
        if str(prob["positive_labels"].iloc[0]) != positive:
            continue
        if str(prob["model"].iloc[0]) not in ENSEMBLES:
            continue
        if int(prob["n_pkts"].iloc[0]) != 10 or int(prob["max_train"].iloc[0]) != 20000:
            continue
        merged = prob.merge(source, left_on="test_row", right_on="row", how="left", validate="one_to_one")
        y = merged["y"].to_numpy(int)
        p = merged["p"].to_numpy(float)
        total = merged["total_packets"].to_numpy(float)
        observed = merged["packet_count"].to_numpy(float)
        q = np.zeros(len(merged), dtype=float)
        valid = total > 0
        q[valid] = estimate_transmitted_fraction(observed[valid], total[valid])
        pass_sum = float(calculate_pass_cost(y).sum())
        tau_theory = float(prob["tau_theory"].iloc[0])
        for threshold in list(thresholds) + [0.5, tau_theory]:
            pred = (p >= threshold).astype(int)
            cost = float(calculate_blocking_cost(y, pred, q, c_fp=20.0, c_fn=1.0).sum())
            rows.append(
                {
                    "model": str(prob["model"].iloc[0]),
                    "seed": int(prob["seed"].iloc[0]),
                    "fold": int(prob["fold"].iloc[0]),
                    "threshold": float(threshold),
                    "test_cost": cost,
                    "pass_cost": pass_sum,
                    "tau_theory": tau_theory,
                }
            )
    return pd.DataFrame(rows)


def plot_curve(frame: pd.DataFrame, path: Path, title: str) -> None:
    figure, axis = plt.subplots(figsize=(8.0, 5.0))
    for model, group in frame.groupby("model"):
        summary = group.groupby("threshold", as_index=False)["test_cost"].mean().sort_values("threshold")
        axis.plot(summary["threshold"], summary["test_cost"], label=model)
        tau = float(group["tau_theory"].mean())
        axis.axvline(tau, linestyle=":", linewidth=1.2)
    pass_cost = float(frame.groupby(["model", "seed", "fold"])["pass_cost"].first().mean())
    axis.axhline(pass_cost, color="black", linestyle="--", linewidth=1.0, label="пропуск всех")
    axis.axvline(0.5, color="gray", linestyle="-.", linewidth=1.0, label="порог 0,5")
    axis.set_xlabel("Порог блокировки")
    axis.set_ylabel("Стоимость на тесте, усл. ед.")
    axis.set_title(title)
    axis.grid(alpha=0.25)
    axis.legend(fontsize="small")
    figure.tight_layout()
    figure.savefig(path, dpi=300)
    plt.close(figure)


def plot_reliability(bins_path: Path, path: Path, title: str) -> None:
    bins = pd.read_csv(bins_path)
    part = bins[(bins["n_pkts"] == 10) & (bins["max_train"] == 20000)]
    part = part[part["model"].isin(ENSEMBLES)]
    figure, axis = plt.subplots(figsize=(6.0, 6.0))
    axis.plot([0, 1], [0, 1], color="black", linestyle="--", linewidth=1)
    for model, group in part.groupby("model"):
        summary = (
            group.groupby("bin")
            .apply(
                lambda item: pd.Series(
                    {
                        "mean_probability": np.average(item["mean_probability"], weights=item["count"]),
                        "observed_rate": np.average(item["observed_positive_rate"], weights=item["count"]),
                        "count": item["count"].sum(),
                    }
                ),
                include_groups=False,
            )
            .reset_index()
        )
        summary = summary[summary["count"] > 0]
        axis.plot(summary["mean_probability"], summary["observed_rate"], marker="o", label=model)
    axis.set_xlabel("Средняя предсказанная вероятность")
    axis.set_ylabel("Наблюдаемая доля положительных")
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1)
    axis.set_title(title)
    axis.grid(alpha=0.25)
    axis.legend(fontsize="small")
    figure.tight_layout()
    figure.savefig(path, dpi=300)
    plt.close(figure)


def plot_sensitivity(path_csv: Path, path_png: Path) -> None:
    frame = pd.read_csv(path_csv)
    part = frame[frame["dataset"] == "CESNET-QUIC22 S 1m"]
    figure, axis = plt.subplots(figsize=(8.0, 5.0))
    for (task, model), group in part.groupby(["positive_labels", "model"]):
        group = group.sort_values("cost_ratio_fp_fn")
        axis.plot(
            group["cost_ratio_fp_fn"],
            group["gain_realized_percent"],
            marker="o",
            label=f"{task}, {model}",
        )
    axis.axhline(0, color="black", linestyle="--", linewidth=1)
    axis.set_xscale("log")
    axis.set_xlabel("Отношение цены ложной блокировки к цене пропуска")
    axis.set_ylabel("Выигрыш по фактической доле, %")
    axis.set_title("CESNET-QUIC22 S, порог tau(q_ср), стоимость по каждому потоку")
    axis.grid(alpha=0.25)
    axis.legend(fontsize="small")
    figure.tight_layout()
    figure.savefig(path_png, dpi=300)
    plt.close(figure)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    curve = realized_curve(
        ROOT / "data" / "cesnet-quic22_s_n1000000_seed42.parquet",
        ROOT / "results" / "independent_quic_s1m",
        "google-www",
    )
    curve.to_csv(OUT / "threshold_cost_curve_s1m_google_www_realized.csv", index=False)
    plot_curve(
        curve,
        OUT / "threshold_cost_curve_s1m_google_www.png",
        "QUIC google-www, 1 000 000 потоков, стоимость по фактической доле",
    )
    plot_reliability(
        ROOT / "results" / "independent_quic_s1m" / "google-www" / "reliability_bins.csv",
        OUT / "reliability_diagram_s1m_google_www.png",
        "Диаграмма надёжности, QUIC google-www, 1 000 000 потоков",
    )
    realized = ROOT / "cost_sensitivity_realized.csv"
    if realized.exists():
        plot_sensitivity(realized, OUT / "cost_sensitivity_s1m_realized.png")
    print(f"Wrote figures to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

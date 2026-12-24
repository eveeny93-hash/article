from pathlib import Path

import pandas as pd
import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_weekly_table_is_aggregated_from_per_seed_rows():
    weekly = ROOT / "results" / "weekly_holdout" / "weekly_holdout.csv"
    table = ROOT / "table_3.csv"
    if not weekly.exists() or not table.exists():
        pytest.skip("weekly holdout outputs are not generated yet")
    source = pd.read_csv(weekly)
    summary = pd.read_csv(table)
    for _, row in summary.iterrows():
        part = source[
            (source["positive_labels"] == row["positive_labels"]) & (source["model"] == row["model"])
        ]
        assert part["seed"].nunique() == row["n_seeds"]
        assert part["pr_auc"].mean() == pytest.approx(row["pr_auc_mean"])
        assert part["pr_auc"].std() == pytest.approx(row["pr_auc_sd"])
        assert part["gain_realized_mixed_counters_percent"].mean() == pytest.approx(
            row["gain_realized_mixed_counters_percent"]
        )


def test_same_seed_repeat_is_not_claimed_without_outputs():
    first = ROOT / "results" / "independent_quic_s1m" / "google-www" / "all_results.csv"
    original = ROOT / "results" / "run_cesnet-quic22-S-1m" / "google-www" / "all_results.csv"
    if not first.exists() or not original.exists():
        pytest.skip("S-1m rerun outputs missing")
    a = pd.read_csv(original)
    b = pd.read_csv(first)
    cols = ["fold", "model", "seed", "n_pkts", "max_train", "pr_auc", "cost_pass_all"]
    merged = a[cols].merge(b[cols], on=["fold", "model", "seed", "n_pkts", "max_train"], suffixes=("_a", "_b"))
    www = merged[merged["model"].isin(["Random Forest", "Градиентный бустинг"])]
    assert len(www) >= 18
    assert (www["pr_auc_a"] - www["pr_auc_b"]).abs().max() < 1e-5
    assert (www["cost_pass_all_a"] - www["cost_pass_all_b"]).abs().max() < 1e-9

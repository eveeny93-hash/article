import numpy as np
import pandas as pd

from experiments.independent_gain_recalc import pool_folds, summarize_seeds
from src.cost_model import calculate_economic_gain, calculate_pass_cost


def test_aggregation_does_not_change_source_costs():
    folds = pd.DataFrame(
        {
            "positive_labels": ["google-www"] * 3,
            "model": ["Random Forest"] * 3,
            "n_pkts": [10] * 3,
            "max_train": [20000] * 3,
            "seed": [42] * 3,
            "fold": [1, 2, 3],
            "cost_pass_all": [10.0, 20.0, 30.0],
            "cost_mean_rho": [9.0, 19.0, 31.0],
            "cost_realized": [11.0, 21.0, 29.0],
            "rho_mean_blocked_positive": [0.8, 0.85, 0.9],
            "pr_auc": [0.6, 0.7, 0.8],
        }
    )
    pooled = pool_folds(folds)
    assert pooled.loc[0, "cost_pass_all"] == 60.0
    assert pooled.loc[0, "cost_realized"] == 61.0
    summary = summarize_seeds(pooled)
    assert summary.loc[0, "n_seeds"] == 1
    y = np.array([1, 1, 0])
    assert calculate_pass_cost(y).sum() == 2.0
    assert np.isfinite(calculate_economic_gain(np.array([1.0, 1.0]), np.array([0.5, 1.5])))

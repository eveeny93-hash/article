from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments.tls_counter_audit import same_flow_tls_comparison
from src.cost_model import estimate_transmitted_fraction


ROOT = Path(__file__).resolve().parents[1]


def test_quic_short_flows_keep_consistent_packet_counters():
    path = ROOT / "data" / "cesnet-quic22_s_n1000000_seed42.parquet"
    if not path.exists():
        pytest.skip("QUIC S parquet is not available")
    frame = pd.read_parquet(path, columns=["flow_total_packets"] + [f"size_{i}" for i in range(1, 31)])
    total = frame["flow_total_packets"].to_numpy(float)
    ppi = (frame[[f"size_{i}" for i in range(1, 31)]].to_numpy(float) != 0).sum(axis=1)
    short = total <= 30
    assert short.any()
    assert np.all(ppi[short] == total[short])


def test_tls_short_flows_omit_packets_from_ppi():
    path = ROOT / "data" / "cesnet-tls22_xs_n200000_seed42_perdate.parquet"
    if not path.exists():
        pytest.skip("TLS parquet is not available")
    frame = pd.read_parquet(path)
    comparison = same_flow_tls_comparison(frame)
    short = comparison["short_flow"] == 1
    assert short.any()
    assert (comparison.loc[short, "ppi_len"] < comparison.loc[short, "total_packets"]).all()
    mixed = comparison.loc[short, "q_mixed_packet_counters"].mean()
    payload = comparison.loc[short, "q_payload_packet_scenario"].mean()
    assert payload > mixed


def test_s1m_google_www_realized_gain_changes_sign():
    path = ROOT / "results" / "independent_quic_s1m" / "recalc" / "summary_independent.csv"
    if not path.exists():
        pytest.skip("independent S-1m recalculation is missing")
    summary = pd.read_csv(path)
    www = summary[summary["positive_labels"] == "google-www"]
    rf = www[www["model"] == "Random Forest"].iloc[0]
    gb = www[www["model"] == "Градиентный бустинг"].iloc[0]
    assert rf["gain_mean_rho_percent"] > 0
    assert gb["gain_mean_rho_percent"] > 0
    assert rf["gain_realized_percent"] < 0
    assert gb["gain_realized_percent"] < 0
    assert 0.80 <= rf["rho_mean_blocked_positive"] <= 0.95
    assert 0.80 <= gb["rho_mean_blocked_positive"] <= 0.95


def test_table_2_matches_pooled_costs():
    table = ROOT / "table_2.csv"
    if not table.exists():
        pytest.skip("table_2.csv has not been generated yet")
    frame = pd.read_csv(table)
    s1m = frame[frame["dataset"] == "CESNET-QUIC22 S 1m"]
    rf = s1m[(s1m["positive_labels"] == "google-www") & (s1m["model"] == "Random Forest")].iloc[0]
    assert rf["gain_realized_percent"] < 0


def test_realized_sensitivity_matches_table_2_at_ratio_20():
    table = ROOT / "table_2.csv"
    sensitivity = ROOT / "cost_sensitivity_realized.csv"
    if not table.exists() or not sensitivity.exists():
        pytest.skip("realized sensitivity outputs are missing")
    gains = pd.read_csv(table)
    sens = pd.read_csv(sensitivity)
    sens = sens[sens["cost_ratio_fp_fn"] == 20.0]
    merged = gains.merge(
        sens,
        on=["dataset", "positive_labels", "model"],
        suffixes=("_table", "_sens"),
    )
    assert len(merged) == len(gains)
    assert (
        merged["gain_realized_percent_table"] - merged["gain_realized_percent_sens"]
    ).abs().max() < 1e-9


def test_q_bounds_on_random_valid_counters():
    rng = np.random.default_rng(7)
    total = rng.integers(1, 500, 500)
    observed = rng.integers(0, 500, 500)
    observed = np.minimum(observed, total)
    q = estimate_transmitted_fraction(observed, total)
    assert np.all((0.0 <= q) & (q <= 1.0))

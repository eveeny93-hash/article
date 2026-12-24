import numpy as np
import pytest

from src.cost_model import (
    calculate_blocking_cost,
    calculate_economic_gain,
    calculate_pass_cost,
    estimate_transmitted_fraction,
    mean_rho_blocking_cost,
)


@pytest.mark.parametrize(
    ("observed", "total", "expected"),
    [(0, 100, 0.0), (50, 100, 0.5), (85, 100, 0.85), (100, 100, 1.0)],
)
def test_transmitted_fraction_boundaries(observed, total, expected):
    assert estimate_transmitted_fraction(observed, total)[()] == pytest.approx(expected)


def test_high_ack_changes_denominator_only_as_scenario():
    q_low_ack = estimate_transmitted_fraction(30, 100)
    q_high_ack = estimate_transmitted_fraction(30, 60)
    assert q_high_ack[()] == pytest.approx(0.5)
    assert q_low_ack[()] == pytest.approx(0.3)


def test_zero_useful_payload():
    assert estimate_transmitted_fraction(0, 100)[()] == 0.0


@pytest.mark.parametrize(
    ("observed", "total"),
    [(-1, 100), (101, 100), (1, 0), (np.nan, 100)],
)
def test_invalid_counters_raise(observed, total):
    with pytest.raises(ValueError):
        estimate_transmitted_fraction(observed, total)


def test_block_pass_and_gain_are_nonnegative_and_use_common_base():
    y = np.array([1, 0, 1, 0])
    pred = np.array([1, 1, 0, 0])
    q = np.array([0.8, 0.1, 0.4, 0.2])
    pass_cost = calculate_pass_cost(y, c_fn=1.0)
    decision = calculate_blocking_cost(y, pred, q, c_fp=20.0, c_fn=1.0)
    assert np.all(pass_cost >= 0)
    assert np.all(decision >= 0)
    assert decision.tolist() == pytest.approx([0.8, 20.0, 1.0, 0.0])
    gain = calculate_economic_gain(pass_cost, decision)
    assert gain == pytest.approx((2.0 - 21.8) / 2.0 * 100.0)


def test_mean_rho_and_realized_rho_can_change_gain_sign():
    y = np.array([1] * 100 + [0] * 20)
    pred = np.array([1] * 95 + [0] * 5 + [1] + [0] * 19)
    q = np.full(len(y), 0.88)
    pass_cost = calculate_pass_cost(y)
    mean_cost = mean_rho_blocking_cost(y, pred, rho_avg=0.51)
    realized = calculate_blocking_cost(y, pred, q)
    assert calculate_economic_gain(pass_cost, mean_cost) > 0
    assert calculate_economic_gain(pass_cost, realized) < 0


def test_property_bounds_and_nonnegative_costs():
    rng = np.random.default_rng(42)
    observed = rng.integers(0, 1000, 1000)
    total = rng.integers(1, 1001, 1000)
    observed = np.minimum(observed, total)
    q = estimate_transmitted_fraction(observed, total)
    assert np.all((q >= 0.0) & (q <= 1.0))
    y = rng.integers(0, 2, 1000)
    pred = rng.integers(0, 2, 1000)
    assert np.all(calculate_blocking_cost(y, pred, q) >= 0.0)
    assert np.all(calculate_pass_cost(y) >= 0.0)


def test_gain_uses_single_pass_all_baseline():
    y = np.array([1, 1, 0])
    pred_a = np.array([1, 0, 0])
    pred_b = np.array([0, 0, 1])
    q = np.array([0.5, 0.5, 0.5])
    base = calculate_pass_cost(y)
    gain_a = calculate_economic_gain(base, calculate_blocking_cost(y, pred_a, q))
    gain_b = calculate_economic_gain(base, calculate_blocking_cost(y, pred_b, q))
    assert np.isfinite(gain_a) and np.isfinite(gain_b)

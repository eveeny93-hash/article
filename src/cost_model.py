"""Per-flow cost model for early blocking of encrypted flows.

All costs are in abstract model units, not currency. The pass-all policy is the
common baseline: every positive flow contributes ``c_fn`` and every negative
flow contributes 0.

Formulas
--------
q_i = observed_i / total_i, clipped only after counters are validated, with
0 <= q_i <= 1.

For a blocking decision on flow i:
- false positive (block a negative flow): C = c_fp
- true positive (block a positive flow): C = c_fn * q_i
  because the already transmitted share q_i cannot be recovered
- if the flow is passed: C = c_fn when positive, else 0

Economic gain:
G = (sum(C_pass) - sum(C_decision)) / sum(C_pass) * 100

Units
-----
- packet or byte counters: non-negative flow quantities of one declared kind
- q: dimensionless fraction
- c_fp, c_fn: model cost units
- G: percent relative to the pass-all baseline

Limitations
-----------
CESNET-TLS22 PPI sequences omit zero-payload packets such as TCP ACK, while
PACKETS/PACKETS_REV include those packets. Dividing a PPI packet count by the
aggregate packet counter is therefore not a measurement of useful transmitted
volume. If ACK and payload cannot be separated, q from mixed counters must be
reported as a scenario estimate, not as a measured useful-byte share.
CESNET-QUIC22 includes QUIC acknowledgements in both the PPI sequence and the
packet counters, so packet-count q is internally consistent as a packet-share
estimate, still not a payload-byte measurement.
"""

from __future__ import annotations

import numpy as np


def _as_float_array(values, name):
    array = np.asarray(values, dtype=float)
    if np.any(~np.isfinite(array)):
        raise ValueError(f"{name} must be finite")
    return array


def estimate_transmitted_fraction(
    observed_packets: int | float | np.ndarray,
    total_packets: int | float | np.ndarray,
    observed_useful_bytes: int | float | np.ndarray | None = None,
    total_useful_bytes: int | float | np.ndarray | None = None,
    allow_inconsistent_counters: bool = False,
) -> np.ndarray:
    """Estimate q = observed / total at the decision point.

    Parameters
    ----------
    observed_packets, total_packets:
        Packet counters of the same declared kind. For QUIC these may be PPI
        packets versus PACKETS+PACKETS_REV. For TLS they are consistent only if
        both sides count payload packets.
    observed_useful_bytes, total_useful_bytes:
        Optional useful-byte counters. If both are given, they replace packet
        counters. Mixed payload-byte / L3-byte pairs must not be passed here.
    allow_inconsistent_counters:
        If False, observed > total raises ValueError. If True, such rows are
        rejected as well, because clipping would hide a counter mismatch.

    Returns
    -------
    ndarray of q in [0, 1].

    Raises
    ------
    ValueError
        On non-finite, negative, zero total, or observed > total.
    """
    use_bytes = observed_useful_bytes is not None or total_useful_bytes is not None
    if use_bytes and (observed_useful_bytes is None or total_useful_bytes is None):
        raise ValueError("both useful-byte counters must be supplied together")
    observed = _as_float_array(
        observed_useful_bytes if use_bytes else observed_packets, "observed amount"
    )
    total = _as_float_array(
        total_useful_bytes if use_bytes else total_packets, "total amount"
    )
    if observed.shape != total.shape:
        observed, total = np.broadcast_arrays(observed, total)
    if np.any(observed < 0) or np.any(total < 0):
        raise ValueError("packet/byte counters must be non-negative")
    if np.any(total == 0):
        raise ValueError("total length must be positive")
    if np.any(observed > total) and not allow_inconsistent_counters:
        raise ValueError("observed amount cannot exceed total flow amount")
    if np.any(observed > total):
        raise ValueError(
            "observed amount exceeds total; mixed TLS counters cannot be clipped into q"
        )
    return np.clip(observed / total, 0.0, 1.0)


def calculate_blocking_cost(
    y: int | np.ndarray,
    pred: int | np.ndarray,
    q: int | float | np.ndarray,
    c_fp: float = 20.0,
    c_fn: float = 1.0,
) -> np.ndarray:
    """Per-flow cost of the blocking policy.

    C_block,i = c_fp                 if pred=1 and y=0
              = c_fn * q_i           if pred=1 and y=1
              = c_fn                 if pred=0 and y=1
              = 0                    if pred=0 and y=0
    """
    y = np.asarray(y, dtype=int)
    pred = np.asarray(pred, dtype=int)
    q = _as_float_array(q, "q")
    y, pred, q = np.broadcast_arrays(y, pred, q)
    if np.any((q < 0) | (q > 1)):
        raise ValueError("q must lie in [0, 1]")
    if c_fp < 0 or c_fn < 0:
        raise ValueError("cost coefficients must be non-negative")
    costs = np.zeros(y.shape, dtype=float)
    costs[(pred == 1) & (y == 0)] = c_fp
    costs[(pred == 1) & (y == 1)] = c_fn * q[(pred == 1) & (y == 1)]
    costs[(pred == 0) & (y == 1)] = c_fn
    return costs


def calculate_pass_cost(y: int | np.ndarray, c_fn: float = 1.0) -> np.ndarray:
    """Pass-all baseline: C_pass,i = c_fn if the flow is positive, else 0."""
    y = np.asarray(y, dtype=int)
    if c_fn < 0:
        raise ValueError("c_fn must be non-negative")
    return np.where(y == 1, float(c_fn), 0.0)


def calculate_economic_gain(
    pass_cost: int | float | np.ndarray,
    decision_cost: int | float | np.ndarray,
) -> float:
    """G = (sum(C_pass) - sum(C_decision)) / sum(C_pass) * 100 percent.

    The baseline is always the pass-all cost of the same flows.
    """
    pass_cost = _as_float_array(pass_cost, "pass_cost")
    decision_cost = _as_float_array(decision_cost, "decision_cost")
    if pass_cost.shape != decision_cost.shape:
        raise ValueError("pass_cost and decision_cost must have equal shapes")
    if np.any(pass_cost < 0) or np.any(decision_cost < 0):
        raise ValueError("costs must be non-negative")
    base = float(pass_cost.sum())
    if base == 0:
        return float("nan")
    return float((base - float(decision_cost.sum())) / base * 100.0)


def mean_rho_blocking_cost(
    y: int | np.ndarray,
    pred: int | np.ndarray,
    rho_avg: float,
    c_fp: float = 20.0,
    c_fn: float = 1.0,
) -> np.ndarray:
    """Legacy cost that charges every blocked positive flow the same mean rho."""
    q = np.full(np.asarray(y).shape, float(rho_avg), dtype=float)
    return calculate_blocking_cost(y, pred, q, c_fp=c_fp, c_fn=c_fn)

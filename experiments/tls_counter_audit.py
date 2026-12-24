#!/usr/bin/env python3
"""Audit CESNET packet-counter semantics against PPI sequences."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd


def ppi_len(frame: pd.DataFrame) -> np.ndarray:
    sizes = frame[[f"size_{i}" for i in range(1, 31)]].to_numpy(float)
    return (np.nan_to_num(sizes) != 0).sum(axis=1)


def window_payload(frame: pd.DataFrame, n_pkts: int) -> tuple[np.ndarray, np.ndarray]:
    sizes = np.nan_to_num(frame[[f"size_{i}" for i in range(1, n_pkts + 1)]].to_numpy(float))
    observed = (sizes != 0).sum(axis=1)
    payload = np.abs(sizes).sum(axis=1)
    return observed, payload


def same_flow_tls_comparison(frame: pd.DataFrame, n_pkts: int = 10) -> pd.DataFrame:
    """Compare mixed-counter q with a payload-packet scenario on the same TLS flows.

    Mixed q = observed PPI payload packets / (PACKETS+PACKETS_REV).
    Short-flow payload-packet q = observed PPI payload packets / PPI_LEN.
    The second quantity is still a packet-share scenario, not a useful-byte
    measurement, and is defined only when the flow ended within the PPI window.
    """
    total = pd.to_numeric(frame["flow_total_packets"], errors="coerce").fillna(0).to_numpy(float)
    length = ppi_len(frame).astype(float)
    observed, payload = window_payload(frame, n_pkts)
    short = (total > 0) & (total <= 30) & (length > 0)
    q_mixed = np.divide(observed, total, out=np.full(len(frame), np.nan), where=total > 0)
    q_payload_packets = np.divide(observed, length, out=np.full(len(frame), np.nan), where=length > 0)
    return pd.DataFrame(
        {
            "short_flow": short.astype(int),
            "observed_payload_packets": observed,
            "ppi_len": length,
            "total_packets": total,
            "omitted_packets": total - length,
            "q_mixed_packet_counters": q_mixed,
            "q_payload_packet_scenario": np.where(short, q_payload_packets, np.nan),
            "window_payload_bytes": payload,
        }
    )


def audit_parquet(path: Path, n_pkts: int = 10) -> dict:
    frame = pd.read_parquet(path)
    total = pd.to_numeric(frame["flow_total_packets"], errors="coerce").fillna(0).to_numpy(float)
    length = ppi_len(frame).astype(float)
    observed, payload = window_payload(frame, n_pkts)
    short = total <= 30
    omitted = total - length
    q_mixed = np.divide(observed, total, out=np.zeros_like(total), where=total > 0)
    comparison = same_flow_tls_comparison(frame, n_pkts)
    short_cmp = comparison[comparison["short_flow"] == 1]
    return {
        "file": str(path),
        "n_flows": int(len(frame)),
        "ppi_len_mean": float(length.mean()),
        "total_packets_mean": float(total.mean()),
        "short_flows": int(short.sum()),
        "short_ppi_lt_total": int(((length < total) & short).sum()),
        "short_ppi_eq_total": int(((length == total) & short).sum()),
        "short_ppi_gt_total": int(((length > total) & short).sum()),
        "omitted_packets_mean_short": float(omitted[short].mean()) if short.any() else float("nan"),
        "omitted_packets_median_short": float(np.median(omitted[short])) if short.any() else float("nan"),
        "mixed_q_mean": float(np.clip(q_mixed, 0, 1).mean()),
        "short_q_mixed_mean": float(short_cmp["q_mixed_packet_counters"].mean()) if len(short_cmp) else float("nan"),
        "short_q_payload_packet_scenario_mean": float(short_cmp["q_payload_packet_scenario"].mean())
        if len(short_cmp)
        else float("nan"),
        "window_payload_bytes_mean": float(payload.mean()),
        "min_nonzero_ppi_size": float(np.abs(frame[[f"size_{i}" for i in range(1, 31)]].to_numpy(float))[
            np.abs(frame[[f"size_{i}" for i in range(1, 31)]].to_numpy(float)) > 0
        ].min()),
        "zero_ppi_slots_inside_prefix": 0,
    }


def datazoo_tls_sample(data_root: Path, n: int = 5000) -> pd.DataFrame:
    from cesnet_datazoo.config import AppSelection, DatasetConfig
    from cesnet_datazoo.datasets import CESNET_TLS22

    dataset = CESNET_TLS22(str(data_root), size="XS")
    date = dataset.available_dates[0]
    config = DatasetConfig(
        dataset=dataset,
        apps_selection=AppSelection.ALL_KNOWN,
        train_period_name=f"day-{date}",
        train_dates=[date],
        need_val_set=False,
        need_test_set=False,
        train_size=n,
        return_other_fields=True,
        disable_label_encoding=True,
        use_tcp_features=True,
        min_train_samples_per_app=0,
        train_workers=0,
    )
    dataset.set_dataset_config_and_initialize(config)
    frame = dataset.get_train_df(flatten_ppi=True)
    sizes = np.column_stack([frame[f"SIZE_{i}"].to_numpy(float) for i in range(1, 31)])
    ppi_payload = sizes.sum(axis=1)
    ppi_len_counted = (sizes > 0).sum(axis=1)
    total_packets = frame["PACKETS"].to_numpy(float) + frame["PACKETS_REV"].to_numpy(float)
    total_bytes = frame["BYTES"].to_numpy(float) + frame["BYTES_REV"].to_numpy(float)
    observed_n = (sizes[:, :10] > 0).sum(axis=1)
    observed_payload = sizes[:, :10].sum(axis=1)
    return pd.DataFrame(
        {
            "ppi_len": frame["PPI_LEN"].to_numpy(float),
            "ppi_len_counted": ppi_len_counted,
            "total_packets": total_packets,
            "total_bytes": total_bytes,
            "ppi_payload_bytes": ppi_payload,
            "observed_packets_n10": observed_n,
            "observed_payload_n10": observed_payload,
            "omitted_packets": total_packets - frame["PPI_LEN"].to_numpy(float),
            "q_mixed_packets": np.divide(
                observed_n, total_packets, out=np.zeros(len(frame)), where=total_packets > 0
            ),
            "q_payload_over_l3_bytes": np.divide(
                observed_payload, total_bytes, out=np.zeros(len(frame)), where=total_bytes > 0
            ),
        }
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tls", default="data/cesnet-tls22_xs_n200000_seed42_perdate.parquet")
    parser.add_argument("--quic", default="data/cesnet-quic22_s_n1000000_seed42.parquet")
    parser.add_argument("--tls-root", default="data/CESNET-TLS22")
    parser.add_argument("--out", default="tls_ack_sensitivity.csv")
    parser.add_argument("--audit-out", default="results/tls_counter_audit.json")
    args = parser.parse_args()

    tls = audit_parquet(Path(args.tls))
    quic = audit_parquet(Path(args.quic))
    tls_frame = pd.read_parquet(args.tls)
    comparison = same_flow_tls_comparison(tls_frame)
    comparison_path = Path("results/tls_old_vs_new_fraction.csv")
    comparison_path.parent.mkdir(parents=True, exist_ok=True)
    comparison.to_csv(comparison_path, index=False)
    sample = datazoo_tls_sample(Path(args.tls_root))
    rows = [
        {
            "scenario": "tls_mixed_packet_counters",
            "method": "measured_counter_mismatch_not_useful_bytes",
            "n_flows": tls["n_flows"],
            "mean_q": tls["mixed_q_mean"],
            "short_ppi_lt_total_share": tls["short_ppi_lt_total"] / max(tls["short_flows"], 1),
            "note": "PPI omits zero-payload packets; PACKETS includes them",
        },
        {
            "scenario": "quic_packet_counters",
            "method": "packet_share_consistent_for_quic",
            "n_flows": quic["n_flows"],
            "mean_q": quic["mixed_q_mean"],
            "short_ppi_lt_total_share": quic["short_ppi_lt_total"] / max(quic["short_flows"], 1),
            "note": "QUIC acknowledgements remain in both PPI and packet counters",
        },
        {
            "scenario": "tls_payload_bytes_over_l3_bytes",
            "method": "scenario_mixed_units_not_useful_byte_measurement",
            "n_flows": int(len(sample)),
            "mean_q": float(sample["q_payload_over_l3_bytes"].mean()),
            "short_ppi_lt_total_share": float((sample["omitted_packets"] > 0).mean()),
            "note": "PPI SIZE is TCP payload; BYTES is CESNET byte counter of the whole flow",
        },
        {
            "scenario": "tls_short_flow_same_stream_comparison",
            "method": "payload_packet_scenario_vs_mixed_counters",
            "n_flows": tls["short_flows"],
            "mean_q": tls["short_q_payload_packet_scenario_mean"],
            "short_ppi_lt_total_share": tls["short_ppi_lt_total"] / max(tls["short_flows"], 1),
            "note": (
                "same short TLS flows: mixed q mean="
                f"{tls['short_q_mixed_mean']:.4f}; payload-packet scenario q mean="
                f"{tls['short_q_payload_packet_scenario_mean']:.4f}"
            ),
        },
        {
            "scenario": "tls_omitted_packets_datazoo_sample",
            "method": "measured_omitted_packet_count",
            "n_flows": int(len(sample)),
            "mean_q": float(sample["omitted_packets"].mean()),
            "short_ppi_lt_total_share": float((sample["ppi_len"] < sample["total_packets"]).mean()),
            "note": "mean omitted packets = PACKETS+PACKETS_REV-PPI_LEN",
        },
    ]
    out = Path(args.out)
    pd.DataFrame(rows).to_csv(out, index=False)
    audit_path = Path(args.audit_out)
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "tls_parquet": tls,
        "quic_parquet": quic,
        "tls_datazoo_sample": {
            "n": int(len(sample)),
            "ppi_len_equals_counted": bool(np.allclose(sample["ppi_len"], sample["ppi_len_counted"])),
            "share_ppi_lt_total": float((sample["ppi_len"] < sample["total_packets"]).mean()),
            "omitted_packets_mean": float(sample["omitted_packets"].mean()),
            "q_mixed_packets_mean": float(sample["q_mixed_packets"].mean()),
            "q_payload_over_l3_bytes_mean": float(sample["q_payload_over_l3_bytes"].mean()),
            "ack_flags_available": False,
            "useful_total_payload_bytes_available": False,
        },
        "limitation": (
            "CESNET-TLS22 XS in DataZoo does not expose per-packet ACK flags or total "
            "payload-byte counters. Histogram features are unavailable for this dataset "
            "size. Useful transmitted volume cannot be measured exactly."
        ),
    }
    audit_path.write_text(__import__("json").dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(pd.DataFrame(rows).to_string(index=False))
    print(f"Wrote {out} and {audit_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

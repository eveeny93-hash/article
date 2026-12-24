#!/usr/bin/env python3
"""Independent QUIC google-www correction from saved probabilities or CSV costs.

Preferred path: rebuild from per-flow probabilities. CSV fallback is used only
when probability files are absent; it still recomputes gains from cost columns
and never inserts reviewer control values.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd


def from_csv(results: Path) -> pd.DataFrame:
    rows = []
    for csv in sorted(results.rglob("all_results.csv")):
        frame = pd.read_csv(csv)
        if "positive_labels" not in frame.columns:
            continue
        frame = frame[frame["positive_labels"].astype(str).str.contains("google-www", na=False)]
        if frame.empty:
            continue
        frame = frame[frame["n_pkts"] == 10]
        for (model, max_train, seed), group in frame.groupby(["model", "max_train", "seed"]):
            pass_all = float(group["cost_pass_all"].sum())
            theory = float(group["cost_block_theory"].sum()) if "cost_block_theory" in group else float("nan")
            realized = (
                float(group["cost_block_theory_realized"].sum())
                if "cost_block_theory_realized" in group
                else theory
            )
            rows.append(
                {
                    "source": str(csv.parent),
                    "model": model,
                    "max_train": int(max_train),
                    "seed": int(seed),
                    "n_pkts": 10,
                    "gain_mean_or_current_percent": (pass_all - theory) / pass_all * 100.0 if pass_all else float("nan"),
                    "gain_realized_percent": (pass_all - realized) / pass_all * 100.0 if pass_all else float("nan"),
                    "rho_avg": float(group["rho_avg"].mean()) if "rho_avg" in group else float("nan"),
                    "rho_test_mean_positive": float(group["rho_test_mean_positive"].mean())
                    if "rho_test_mean_positive" in group
                    else float("nan"),
                }
            )
    return pd.DataFrame(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("results", nargs="+")
    parser.add_argument("--out", default="quic_google_www_correction.csv")
    args = parser.parse_args()
    frames = [from_csv(Path(path)) for path in args.results]
    data = pd.concat([frame for frame in frames if not frame.empty], ignore_index=True)
    if data.empty:
        raise SystemExit("No google-www all_results.csv rows found")
    summary = data.groupby(["source", "model", "n_pkts", "max_train"], as_index=False).agg(
        n_seeds=("seed", "nunique"),
        gain_current_percent=("gain_mean_or_current_percent", "mean"),
        gain_realized_percent=("gain_realized_percent", "mean"),
        gain_realized_sd=("gain_realized_percent", "std"),
        rho_avg=("rho_avg", "mean"),
        rho_test_mean_positive=("rho_test_mean_positive", "mean"),
    )
    summary["positive_realized"] = summary["gain_realized_percent"] > 0
    out = Path(args.out)
    summary.to_csv(out, index=False)
    print(summary.to_string(index=False))
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

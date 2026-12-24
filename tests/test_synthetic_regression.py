import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LEGACY_METRICS_SHA256 = "293d792c94a623a96428db24cde5ab6ff41f116e36f22d1fbc900339a44567f8"
STABLE_COLUMNS = [
    "fold",
    "model",
    "n_pkts",
    "positive_labels",
    "positive_category",
    "max_wait_ms",
    "n_total",
    "n_train_available",
    "n_train",
    "n_tune",
    "n_calibration",
    "n_threshold",
    "n_test",
    "pos_train",
    "pos_tune",
    "pos_calibration",
    "pos_threshold",
    "pos_test",
    "selected_tune_pr_auc",
    "rho_avg",
    "rho_available",
    "wait_median_ms",
    "wait_p95_ms",
    "pr_auc",
    "brier",
    "ece",
    "TP",
    "FP",
    "FN",
    "TN",
    "accuracy",
    "precision",
    "recall",
    "f1",
    "fpr",
    "cost_pass_all",
    "cost_block_argmax",
    "cost_block_theory",
    "tau_theory",
    "tau_star",
    "cost_block_tau_star",
    "gain_tau_star_vs_pass_all",
    "gain_tau_star_ci_low",
    "gain_tau_star_ci_high",
    "gain_tau_star_relative",
    "gain_tau_star_relative_ci_low",
    "gain_tau_star_relative_ci_high",
    "cost_three_action",
    "abstain_share",
    "blocked_share_tau_star",
]


def _run_synthetic(tmp_path: Path, name: str) -> tuple[int, str]:
    """Запускает synthetic-прогон и возвращает (число строк, digest стабильных метрик)."""
    output = tmp_path / name
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "compare_models.py"),
            "--synthetic",
            "--windows",
            "10",
            "--main-window",
            "10",
            "--bootstrap",
            "20",
            "--out",
            str(output),
        ],
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )

    results = pd.read_csv(output / "all_results.csv")
    payload = results[STABLE_COLUMNS].round(10).to_json(orient="split", double_precision=10)
    return len(results), hashlib.sha256(payload.encode("utf-8")).hexdigest()


def test_default_synthetic_results_match_legacy_metrics(tmp_path):
    n_rows, digest = _run_synthetic(tmp_path, "synthetic")

    assert n_rows == 21
    # Эталон LEGACY_METRICS_SHA256 получен на Windows (Python 3.11.9). Плавающая
    # арифметика (BLAS/CPU-диспетчеризация) зависит от платформы, поэтому точный
    # digest воспроизводим только на ней; см. REVISION_NOTES.md про одну платформу.
    if os.name == "nt":
        assert digest == LEGACY_METRICS_SHA256
        return
    # На остальных платформах эталон неприменим; проверяем детерминизм:
    # повторный прогон с теми же параметрами должен дать тот же digest.
    n_rows_repeat, digest_repeat = _run_synthetic(tmp_path, "synthetic_repeat")
    assert n_rows_repeat == n_rows
    assert digest_repeat == digest

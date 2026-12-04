"""Statistical facade for the v3.0+ leaderboard.

Re-exports the pure-Python bootstrap / McNemar helpers from
:mod:`banglatau.metrics` and :mod:`banglatau.metrics.stats`.
"""

from __future__ import annotations

from banglatau.metrics import aggregate, pass_hat_k
from banglatau.metrics.stats import (
    BootstrapCI,
    BootstrapDiffCI,
    McNemarResult,
    ablation_mcnemar_report,
    bootstrap_ci,
    mcnemar_test,
    paired_bootstrap_diff_ci,
)

__all__ = [
    "BootstrapCI",
    "BootstrapDiffCI",
    "McNemarResult",
    "ablation_mcnemar_report",
    "aggregate",
    "bootstrap_ci",
    "mcnemar_test",
    "paired_bootstrap_diff_ci",
    "pass_hat_k",
]

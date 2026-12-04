"""Statistical evaluation utilities for BanglaTau v3.0.

Provides pure-Python (zero paid/heavy dependencies) statistical tests:
* 95% (or configurable) bootstrap confidence intervals (``bootstrap_ci``,
  ``paired_bootstrap_diff_ci``)
* Paired McNemar's test p-values with exact binomial calculation for small
  discordant pairs (``b + c <= 25``) and Edwards continuity-corrected
  chi-squared approximation otherwise (``mcnemar_test``)
* Pre-normalization ablation evaluation comparing baseline vs.
  ``--pre-normalize`` runs (``ablation_mcnemar_report``)
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

__all__ = [
    "BootstrapCI",
    "BootstrapDiffCI",
    "McNemarResult",
    "ablation_mcnemar_report",
    "bootstrap_ci",
    "mcnemar_test",
    "paired_bootstrap_diff_ci",
]


@dataclass(frozen=True)
class BootstrapCI:
    """Point estimate and bootstrap confidence interval."""

    mean: float
    ci_low: float
    ci_high: float
    std_err: float
    n: int
    confidence: float = 0.95

    def as_dict(self) -> dict[str, Any]:
        return {
            "mean": self.mean,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "std_err": self.std_err,
            "n": self.n,
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class BootstrapDiffCI:
    """Paired difference (treatment - baseline) and bootstrap confidence interval."""

    delta: float
    ci_low: float
    ci_high: float
    n: int
    confidence: float = 0.95

    def as_dict(self) -> dict[str, Any]:
        return {
            "delta": self.delta,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "n": self.n,
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class McNemarResult:
    """Paired McNemar's test contingency counts and two-sided p-value."""

    n_both_pass: int  # n11
    n_baseline_only: int  # n10 (b: baseline pass, treatment fail)
    n_treatment_only: int  # n01 (c: baseline fail, treatment pass)
    n_both_fail: int  # n00
    statistic: float
    p_value: float
    exact: bool
    significant_05: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "n_both_pass": self.n_both_pass,
            "n_baseline_only": self.n_baseline_only,
            "n_treatment_only": self.n_treatment_only,
            "n_both_fail": self.n_both_fail,
            "statistic": self.statistic,
            "p_value": self.p_value,
            "exact": self.exact,
            "significant_05": self.significant_05,
        }


def bootstrap_ci(
    values: Sequence[float],
    *,
    n_resamples: int = 10_000,
    confidence: float = 0.95,
    seed: int = 0,
) -> BootstrapCI:
    """Compute mean and deterministic percentile bootstrap confidence interval."""
    n = len(values)
    if n == 0:
        return BootstrapCI(mean=0.0, ci_low=0.0, ci_high=0.0, std_err=0.0, n=0, confidence=confidence)
    mean_val = sum(values) / n
    if n == 1:
        val = round(mean_val, 4)
        return BootstrapCI(mean=val, ci_low=val, ci_high=val, std_err=0.0, n=1, confidence=confidence)

    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(n_resamples):
        total = sum(values[rng.randrange(n)] for _ in range(n))
        means.append(total / n)
    means.sort()

    alpha = 1.0 - confidence
    lo_idx = max(0, int((alpha / 2.0) * (n_resamples - 1)))
    hi_idx = min(n_resamples - 1, int((1.0 - alpha / 2.0) * (n_resamples - 1)))
    boot_mean = sum(means) / len(means)
    var = sum((m - boot_mean) ** 2 for m in means) / max(1, len(means) - 1)
    return BootstrapCI(
        mean=round(mean_val, 4),
        ci_low=round(means[lo_idx], 4),
        ci_high=round(means[hi_idx], 4),
        std_err=round(math.sqrt(var), 4),
        n=n,
        confidence=confidence,
    )


def paired_bootstrap_diff_ci(
    baseline: Sequence[float],
    treatment: Sequence[float],
    *,
    n_resamples: int = 10_000,
    confidence: float = 0.95,
    seed: int = 0,
) -> BootstrapDiffCI:
    """Compute paired ``treatment - baseline`` bootstrap CI."""
    if len(baseline) != len(treatment):
        raise ValueError("baseline and treatment sequences must have equal length")
    diffs = [float(t) - float(b) for b, t in zip(baseline, treatment, strict=True)]
    ci = bootstrap_ci(diffs, n_resamples=n_resamples, confidence=confidence, seed=seed)
    return BootstrapDiffCI(
        delta=ci.mean,
        ci_low=ci.ci_low,
        ci_high=ci.ci_high,
        n=ci.n,
        confidence=confidence,
    )


def _exact_binomial_two_sided(k: int, n: int) -> float:
    """Exact two-sided binomial p-value for p=0.5 with ``k`` out of ``n`` trials."""
    if n == 0:
        return 1.0
    lo = min(k, n - k)
    tail = sum(math.comb(n, i) for i in range(lo + 1)) * (0.5**n)
    return min(1.0, 2.0 * tail)


def mcnemar_test(
    baseline_outcomes: Sequence[int | bool],
    treatment_outcomes: Sequence[int | bool],
    *,
    exact_threshold: int = 25,
) -> McNemarResult:
    """Paired McNemar's test on binary (0/1) outcomes.

    Uses exact two-sided binomial test when discordant count ``b + c <= exact_threshold``,
    and Edwards continuity-corrected chi-squared statistic otherwise.
    """
    if len(baseline_outcomes) != len(treatment_outcomes):
        raise ValueError("baseline_outcomes and treatment_outcomes must have equal length")

    n11 = n10 = n01 = n00 = 0
    for b_raw, t_raw in zip(baseline_outcomes, treatment_outcomes, strict=True):
        b = bool(b_raw)
        t = bool(t_raw)
        if b and t:
            n11 += 1
        elif b and not t:
            n10 += 1
        elif not b and t:
            n01 += 1
        else:
            n00 += 1

    disc = n10 + n01
    if disc == 0:
        return McNemarResult(
            n_both_pass=n11,
            n_baseline_only=n10,
            n_treatment_only=n01,
            n_both_fail=n00,
            statistic=0.0,
            p_value=1.0,
            exact=True,
            significant_05=False,
        )

    if disc <= exact_threshold:
        p_val = _exact_binomial_two_sided(min(n10, n01), disc)
        stat = float((abs(n10 - n01) - 1) ** 2) / disc if abs(n10 - n01) >= 1 else 0.0
        return McNemarResult(
            n_both_pass=n11,
            n_baseline_only=n10,
            n_treatment_only=n01,
            n_both_fail=n00,
            statistic=round(stat, 4),
            p_value=round(p_val, 6),
            exact=True,
            significant_05=p_val < 0.05,
        )

    # Edwards continuity-corrected McNemar chi^2 (1 df): P(X^2 >= stat) = erfc(sqrt(stat/2))
    stat = ((abs(n10 - n01) - 1.0) ** 2) / disc
    p_val = math.erfc(math.sqrt(stat / 2.0))
    return McNemarResult(
        n_both_pass=n11,
        n_baseline_only=n10,
        n_treatment_only=n01,
        n_both_fail=n00,
        statistic=round(stat, 4),
        p_value=round(p_val, 6),
        exact=False,
        significant_05=p_val < 0.05,
    )


def _extract_task_binary_rewards(docs: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Map ``domain:condition:task_id`` -> binary pass (first trial reward or majority)."""
    out: dict[str, int] = {}
    for doc in docs:
        dom = str(doc.get("domain") or "")
        cond = str(doc.get("condition_id") or doc.get("condition") or "")
        tasks = doc.get("tasks") or {}
        if not isinstance(tasks, Mapping):
            continue
        for tid, trials in tasks.items():
            if not isinstance(trials, list) or not trials:
                continue
            rewards = [int(t.get("reward", 0)) for t in trials if isinstance(t, Mapping)]
            if rewards:
                out[f"{dom}:{cond}:{tid}"] = int(all(r == 1 for r in rewards))
    return out


def ablation_mcnemar_report(
    baseline_docs: Sequence[Mapping[str, Any]],
    treatment_docs: Sequence[Mapping[str, Any]],
    *,
    n_resamples: int = 10_000,
    seed: int = 0,
) -> dict[str, Any]:
    """Compare baseline vs. ``--pre-normalize`` (or treatment) result documents.

    Computes paired 95% bootstrap CIs and paired McNemar's test p-values overall
    and per condition.
    """
    base_map = _extract_task_binary_rewards(baseline_docs)
    treat_map = _extract_task_binary_rewards(treatment_docs)
    shared_keys = sorted(set(base_map) & set(treat_map))
    if not shared_keys:
        return {
            "n_paired": 0,
            "baseline_pass_rate": 0.0,
            "treatment_pass_rate": 0.0,
            "bootstrap_diff_ci": BootstrapDiffCI(0.0, 0.0, 0.0, 0).as_dict(),
            "mcnemar": McNemarResult(0, 0, 0, 0, 0.0, 1.0, True, False).as_dict(),
            "by_condition": {},
        }

    base_vec = [base_map[k] for k in shared_keys]
    treat_vec = [treat_map[k] for k in shared_keys]
    diff_ci = paired_bootstrap_diff_ci(base_vec, treat_vec, n_resamples=n_resamples, seed=seed)
    mcn = mcnemar_test(base_vec, treat_vec)

    by_cond: dict[str, Any] = {}
    conds = sorted({k.split(":")[1] for k in shared_keys})
    for cond in conds:
        c_keys = [k for k in shared_keys if k.split(":")[1] == cond]
        cb = [base_map[k] for k in c_keys]
        ct = [treat_map[k] for k in c_keys]
        by_cond[cond] = {
            "n_paired": len(c_keys),
            "baseline_pass_rate": round(sum(cb) / len(cb), 4),
            "treatment_pass_rate": round(sum(ct) / len(ct), 4),
            "bootstrap_diff_ci": paired_bootstrap_diff_ci(
                cb, ct, n_resamples=n_resamples, seed=seed
            ).as_dict(),
            "mcnemar": mcnemar_test(cb, ct).as_dict(),
        }

    return {
        "n_paired": len(shared_keys),
        "baseline_pass_rate": round(sum(base_vec) / len(base_vec), 4),
        "treatment_pass_rate": round(sum(treat_vec) / len(treat_vec), 4),
        "bootstrap_diff_ci": diff_ci.as_dict(),
        "mcnemar": mcn.as_dict(),
        "by_condition": by_cond,
    }

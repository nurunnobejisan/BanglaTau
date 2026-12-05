"""Blind human annotation export and inter-annotator / judge calibration.

Supports:
* ``banglatau annotate export`` — exports stratified blind samples from
  ``results/*.json`` (stripping ``agent_model`` / ``user_model`` into a separate
  key file so human raters cannot see model identities).
* ``banglatau annotate evaluate`` — computes Cohen's kappa, Krippendorff's
  nominal alpha, and confusion matrices comparing rule-based detectors +
  ``judges.py`` against human gold labels, writing ``results/calibration_report.json``.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from banglatau.judges import evaluate_episode_labels
from banglatau.paths import results_dir

__all__ = [
    "cohens_kappa",
    "confusion_matrix",
    "evaluate_annotations",
    "export_blind_samples",
    "krippendorffs_alpha_nominal",
]


def cohens_kappa(y_true: Sequence[str], y_pred: Sequence[str]) -> float:
    """Compute unweighted Cohen's kappa over categorical labels."""
    if len(y_true) != len(y_pred) or not y_true:
        return 0.0
    n = len(y_true)
    agree = sum(1 for a, b in zip(y_true, y_pred, strict=True) if a == b)
    p_o = agree / n
    c_true = Counter(y_true)
    c_pred = Counter(y_pred)
    cats = set(c_true) | set(c_pred)
    p_e = sum((c_true[k] / n) * (c_pred[k] / n) for k in cats)
    if abs(1.0 - p_e) < 1e-12:
        return 1.0 if abs(1.0 - p_o) < 1e-12 else 0.0
    return round((p_o - p_e) / (1.0 - p_e), 4)


def krippendorffs_alpha_nominal(ratings_per_item: Sequence[Sequence[str]]) -> float:
    """Nominal Krippendorff's alpha across items with >=2 raters each."""
    usable = [list(r) for r in ratings_per_item if len(r) >= 2]
    if not usable:
        return 0.0
    total_pairs = 0.0
    disagree_obs = 0.0
    overall_counts: Counter[str] = Counter()
    total_units = 0

    for item_ratings in usable:
        m = len(item_ratings)
        counts = Counter(item_ratings)
        overall_counts.update(counts)
        total_units += m
        for c_k in counts.values():
            disagree_obs += c_k * (m - c_k) / (m - 1)
        total_pairs += m

    if total_pairs <= 0 or total_units <= 1:
        return 0.0
    d_o = disagree_obs / total_pairs
    d_e_num = sum(n_c * (total_units - n_c) for n_c in overall_counts.values())
    d_e = d_e_num / (total_units * (total_units - 1))
    if d_e <= 1e-12:
        return 1.0 if d_o <= 1e-12 else 0.0
    return round(1.0 - (d_o / d_e), 4)


def confusion_matrix(y_true: Sequence[str], y_pred: Sequence[str]) -> dict[str, dict[str, int]]:
    """Return ``{gold_label: {pred_label: count}}`` confusion matrix."""
    labels = sorted(set(y_true) | set(y_pred))
    matrix: dict[str, dict[str, int]] = {g: dict.fromkeys(labels, 0) for g in labels}
    for g, p in zip(y_true, y_pred, strict=True):
        matrix[g][p] += 1
    return matrix


def export_blind_samples(
    paths: Sequence[Path],
    out_dir: Path,
    *,
    max_samples: int = 100,
    seed: int = 42,
) -> dict[str, Any]:
    """Export stratified blind trajectory items hiding model identities."""
    out_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            files.extend(
                sorted(
                    f
                    for f in p.glob("*.json")
                    if f.name not in {"leaderboard.json", "compare.json", "calibration_report.json"}
                )
            )
        elif p.exists():
            files.append(p)

    strata: dict[tuple[str, str], list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    for f in files:
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict) or "tasks" not in doc:
            continue
        domain = str(doc.get("domain", "unknown"))
        cond = str(doc.get("condition_id") or doc.get("condition") or "unknown")
        for task_id, trials in sorted((doc.get("tasks") or {}).items()):
            for t_idx, trial in enumerate(trials):
                detail = trial.get("detail") or {}
                raw_key = f"{doc.get('run_id')}:{domain}:{cond}:{task_id}:{t_idx}"
                sample_id = "blind-" + hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:12]
                blind_item = {
                    "sample_id": sample_id,
                    "domain": domain,
                    "condition": cond,
                    "task_id": task_id,
                    "expected_script": detail.get("expected_script", ""),
                    "expected_address_form": detail.get("expected_address_form", "apni"),
                    "transcript": detail.get("transcript", []),
                    "tool_calls": detail.get("tool_call_specs", []),
                    "reward": int(trial.get("reward", 0)),
                    "failure_labels": list(trial.get("failure_labels") or []),
                    "human_labels": {
                        "task_success": None,
                        "cmi_bucket": None,
                        "register_label": None,
                        "first_error_source": None,
                        "notes": "",
                    },
                }
                secret_key = {
                    "sample_id": sample_id,
                    "agent_model": doc.get("agent_model"),
                    "user_model": doc.get("user_model"),
                    "run_id": doc.get("run_id"),
                    "source_file": f.name,
                    "trial_index": t_idx,
                }
                strata[(domain, cond)].append((blind_item, secret_key))

    rng = random.Random(seed)
    for items in strata.values():
        rng.shuffle(items)

    selected: list[tuple[dict[str, Any], dict[str, Any]]] = []
    keys_sorted = sorted(strata)
    idx = 0
    while len(selected) < max_samples and keys_sorted:
        progressed = False
        for k in keys_sorted:
            if idx < len(strata[k]) and len(selected) < max_samples:
                selected.append(strata[k][idx])
                progressed = True
        if not progressed:
            break
        idx += 1

    samples_path = out_dir / "blind_samples.jsonl"
    key_path = out_dir / "blind_key_DO_NOT_SHARE.jsonl"
    with samples_path.open("w", encoding="utf-8") as sfh, key_path.open("w", encoding="utf-8") as kfh:
        for blind_item, secret_key in selected:
            sfh.write(json.dumps(blind_item, ensure_ascii=False) + "\n")
            kfh.write(json.dumps(secret_key, ensure_ascii=False) + "\n")

    return {
        "exported": len(selected),
        "strata": len(strata),
        "samples_file": str(samples_path),
        "key_file": str(key_path),
    }


def evaluate_annotations(
    annotated_jsonl: Path,
    *,
    out_report: Path | None = None,
    judge_model: Any | None = None,
) -> dict[str, Any]:
    """Compare rule-based + judge detectors against human gold annotations."""
    items: list[dict[str, Any]] = []
    if annotated_jsonl.exists():
        for line in annotated_jsonl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                items.append(json.loads(line))

    dimensions = ("task_success", "cmi_bucket", "register_label", "first_error_source")
    gold_by_dim: dict[str, list[str]] = {d: [] for d in dimensions}
    pred_by_dim: dict[str, list[str]] = {d: [] for d in dimensions}
    alpha_items_by_dim: dict[str, list[list[str]]] = {d: [] for d in dimensions}

    scored_count = 0
    for item in items:
        human = item.get("human_labels") or {}
        if all(human.get(d) is None for d in dimensions):
            continue
        scored_count += 1
        pred = evaluate_episode_labels(item, judge_model=judge_model).as_dict()
        multi_raters = item.get("annotator_ratings") or []
        for dim in dimensions:
            if human.get(dim) is not None:
                g_val = str(human[dim])
                p_val = str(pred[dim])
                gold_by_dim[dim].append(g_val)
                pred_by_dim[dim].append(p_val)
                if multi_raters:
                    vals = [str(r[dim]) for r in multi_raters if r.get(dim) is not None]
                    if len(vals) >= 2:
                        alpha_items_by_dim[dim].append(vals)
                else:
                    alpha_items_by_dim[dim].append([g_val, p_val])

    metrics: dict[str, Any] = {}
    for dim in dimensions:
        g_list = gold_by_dim[dim]
        p_list = pred_by_dim[dim]
        acc = (
            round(sum(1 for a, b in zip(g_list, p_list, strict=True) if a == b) / len(g_list), 4)
            if g_list
            else None
        )
        metrics[dim] = {
            "n": len(g_list),
            "accuracy": acc,
            "cohens_kappa": cohens_kappa(g_list, p_list) if g_list else None,
            "krippendorffs_alpha": (
                krippendorffs_alpha_nominal(alpha_items_by_dim[dim])
                if alpha_items_by_dim[dim]
                else None
            ),
            "confusion_matrix": confusion_matrix(g_list, p_list) if g_list else {},
        }

    report = {
        "schema_version": 1,
        "status": "calibrated" if scored_count > 0 else "awaiting_human_annotations",
        "total_items": len(items),
        "annotated_items": scored_count,
        "dimensions": metrics,
    }
    target = out_report or (results_dir() / "calibration_report.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report

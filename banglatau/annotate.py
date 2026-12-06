"""Blind human annotation pack export and inter-annotator calibration."""

from __future__ import annotations

import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from banglatau.judges import RuleJudge
from banglatau.paths import results_dir
from banglatau.realism.engine import address_form_of, detect_script

__all__ = [
    "cohens_kappa",
    "confusion_matrix",
    "evaluate_annotations",
    "export_blind_sample",
    "krippendorffs_alpha",
]

CSV_FIELDS = [
    "sample_id",
    "domain",
    "condition",
    "task_id",
    "trial_index",
    "expected_script",
    "expected_address_form",
    "transcript_preview",
    "rule_reward",
    "rule_script_ok",
    "rule_address_form",
    "rule_failure_labels",
    "human_task_success",
    "human_cmi_tier",
    "human_script_ok",
    "human_address_form",
    "human_first_error_source",
    "annotator_id",
    "notes",
]


def _blind_id(agent_model: str, domain: str, cond: str, task_id: str, trial_idx: int) -> str:
    digest = hashlib.sha256(
        f"{agent_model}|{domain}|{cond}|{task_id}|{trial_idx}".encode()
    ).hexdigest()[:10]
    return f"ann-{digest}"


def _format_transcript(transcript: Sequence[dict[str, Any]]) -> str:
    parts: list[str] = []
    for turn in transcript:
        role = str(turn.get("role", "?")).upper()
        if role == "TOOL":
            name = str(turn.get("name", ""))
            parts.append(f"[TOOL:{name}] {str(turn.get('content', ''))[:160]}")
        else:
            parts.append(f"[{role}] {turn.get('content', '')}")
    return " || ".join(parts)


def _collect_episode_records(paths: Sequence[Path]) -> list[dict[str, Any]]:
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

    records: list[dict[str, Any]] = []
    for f in files:
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict) or "tasks" not in doc:
            continue
        domain = str(doc.get("domain") or "")
        cond = str(doc.get("condition_id") or doc.get("condition") or "")
        agent_model = str(doc.get("agent_model") or "")
        for task_id, trials in sorted((doc.get("tasks") or {}).items()):
            for t_idx, trial in enumerate(trials):
                detail = trial.get("detail") or {}
                transcript = detail.get("transcript") or []
                agent_text = "\n".join(
                    str(m.get("content", ""))
                    for m in transcript
                    if isinstance(m, dict) and m.get("role") == "assistant"
                )
                exp_script = "banglish" if cond == "C2" else ("english" if cond == "C0" else "bangla")
                rule_script_ok = (
                    int(detect_script(agent_text) in {exp_script, "mixed"})
                    if agent_text and exp_script != "english"
                    else int(detect_script(agent_text) == "english")
                    if agent_text
                    else 0
                )
                rule_addr = (address_form_of(agent_text) or "neutral") if agent_text else "neutral"
                sid = _blind_id(agent_model, domain, cond, task_id, t_idx)
                records.append(
                    {
                        "sample_id": sid,
                        "domain": domain,
                        "condition": cond,
                        "task_id": task_id,
                        "trial_index": t_idx,
                        "expected_script": exp_script,
                        "expected_address_form": "apni",
                        "transcript": transcript,
                        "transcript_preview": _format_transcript(transcript),
                        "agent_text": agent_text,
                        "reward": int(trial.get("reward", 0)),
                        "rule_reward": int(trial.get("reward", 0)),
                        "rule_script_ok": rule_script_ok,
                        "rule_address_form": rule_addr,
                        "rule_failure_labels": list(trial.get("failure_labels") or []),
                        "quarantine_reason": trial.get("quarantine_reason"),
                        "_hidden_agent_model": agent_model,
                    }
                )
    return records


def export_blind_sample(
    paths: Sequence[Path],
    *,
    out_csv: Path,
    out_jsonl: Path | None = None,
    n: int = 40,
    seed: int = 0,
) -> dict[str, Any]:
    """Export a stratified blind annotation sample across (domain, condition)."""
    records = _collect_episode_records(paths)
    rng = random.Random(seed)
    by_stratum: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for rec in records:
        by_stratum[(rec["domain"], rec["condition"])].append(rec)
    for items in by_stratum.values():
        rng.shuffle(items)

    selected: list[dict[str, Any]] = []
    strata = sorted(by_stratum)
    while len(selected) < n and any(by_stratum[k] for k in strata):
        for k in strata:
            if len(selected) >= n:
                break
            if by_stratum[k]:
                selected.append(by_stratum[k].pop())

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for rec in selected:
            writer.writerow(
                {
                    "sample_id": rec["sample_id"],
                    "domain": rec["domain"],
                    "condition": rec["condition"],
                    "task_id": rec["task_id"],
                    "trial_index": rec["trial_index"],
                    "expected_script": rec["expected_script"],
                    "expected_address_form": rec["expected_address_form"],
                    "transcript_preview": rec["transcript_preview"],
                    "rule_reward": rec["rule_reward"],
                    "rule_script_ok": rec["rule_script_ok"],
                    "rule_address_form": rec["rule_address_form"],
                    "rule_failure_labels": "|".join(rec["rule_failure_labels"]),
                    "human_task_success": "",
                    "human_cmi_tier": "",
                    "human_script_ok": "",
                    "human_address_form": "",
                    "human_first_error_source": "",
                    "annotator_id": "",
                    "notes": "",
                }
            )

    if out_jsonl is not None:
        out_jsonl.parent.mkdir(parents=True, exist_ok=True)
        lines = []
        for rec in selected:
            blind = {k: v for k, v in rec.items() if not k.startswith("_hidden")}
            lines.append(json.dumps(blind, ensure_ascii=False))
        out_jsonl.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    return {
        "total_available": len(records),
        "exported": len(selected),
        "out_csv": str(out_csv),
        "out_jsonl": str(out_jsonl) if out_jsonl else None,
        "strata": dict(sorted(Counter(f"{r['domain']}/{r['condition']}" for r in selected).items())),
    }


def cohens_kappa(labels_a: Sequence[str | int], labels_b: Sequence[str | int]) -> float:
    """Compute Cohen's kappa for two aligned label sequences."""
    if len(labels_a) != len(labels_b):
        raise ValueError("label sequences must have equal length")
    n = len(labels_a)
    if n == 0:
        return 0.0
    a = [str(x) for x in labels_a]
    b = [str(x) for x in labels_b]
    p_o = sum(1 for x, y in zip(a, b, strict=True) if x == y) / n
    ca = Counter(a)
    cb = Counter(b)
    cats = set(ca) | set(cb)
    p_e = sum((ca[c] / n) * (cb[c] / n) for c in cats)
    if p_e >= 1.0:
        return 1.0 if p_o == 1.0 else 0.0
    return round((p_o - p_e) / (1.0 - p_e), 4)


def krippendorffs_alpha(units: Sequence[Sequence[str | int | None]]) -> float:
    """Compute nominal Krippendorff's alpha across annotators (None = missing)."""
    pair_counts: Counter[tuple[str, str]] = Counter()
    total_vals: Counter[str] = Counter()
    total_n = 0
    for unit in units:
        vals = [str(v) for v in unit if v is not None and str(v).strip() != ""]
        m = len(vals)
        if m < 2:
            continue
        total_n += m
        for v in vals:
            total_vals[v] += 1
        for i in range(m):
            for j in range(m):
                if i != j:
                    pair_counts[(vals[i], vals[j])] += int(vals[i] != vals[j])
    if total_n < 2:
        return 0.0
    disagreements = sum(pair_counts.values())
    # Weight each unit pair by 1/(m_u - 1) via normalized counts:
    d_o_num = 0.0
    for unit in units:
        vals = [str(v) for v in unit if v is not None and str(v).strip() != ""]
        m = len(vals)
        if m < 2:
            continue
        unit_dis = sum(1 for i in range(m) for j in range(m) if i != j and vals[i] != vals[j])
        d_o_num += unit_dis / (m - 1)
    d_o = d_o_num / total_n

    d_e_num = sum(c * (total_n - c) for c in total_vals.values())
    d_e = d_e_num / (total_n * (total_n - 1))
    if d_e == 0.0:
        return 1.0 if disagreements == 0 else 0.0
    return round(1.0 - (d_o / d_e), 4)


def confusion_matrix(
    gold: Sequence[str | int],
    pred: Sequence[str | int],
) -> dict[str, dict[str, int]]:
    """Return nested dict ``matrix[gold_label][pred_label] = count``."""
    matrix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for g, p in zip(gold, pred, strict=True):
        matrix[str(g)][str(p)] += 1
    return {k: dict(v) for k, v in sorted(matrix.items())}


def evaluate_annotations(
    annotations_csv: Path,
    *,
    out_json: Path | None = None,
    out_md: Path | None = None,
) -> dict[str, Any]:
    """Compute human-vs-rule/judge calibration agreement and confusion matrices."""
    rows: list[dict[str, str]] = []
    with annotations_csv.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if str(row.get("human_task_success", "")).strip() != "":
                rows.append(row)

    judge = RuleJudge()
    gold_success: list[str] = []
    rule_success: list[str] = []
    judge_success: list[str] = []
    gold_script: list[str] = []
    rule_script: list[str] = []
    gold_addr: list[str] = []
    rule_addr: list[str] = []
    gold_err: list[str] = []
    judge_err: list[str] = []

    by_sample_annotators: dict[str, dict[str, str]] = defaultdict(dict)

    for row in rows:
        sid = row["sample_id"]
        ann = (row.get("annotator_id") or "default").strip() or "default"
        by_sample_annotators[sid][ann] = row["human_task_success"].strip()

        gold_success.append(row["human_task_success"].strip())
        rule_success.append(str(row.get("rule_reward", "")).strip())

        pred = judge.predict(
            {
                "reward": int(row.get("rule_reward") or 0),
                "expected_script": row.get("expected_script", ""),
                "agent_text": row.get("transcript_preview", ""),
                "rule_failure_labels": [
                    x for x in str(row.get("rule_failure_labels", "")).split("|") if x
                ],
            }
        )
        judge_success.append(str(pred.task_success))

        if row.get("human_script_ok", "").strip() != "":
            gold_script.append(row["human_script_ok"].strip())
            rule_script.append(str(row.get("rule_script_ok", "")).strip())
        if row.get("human_address_form", "").strip() != "":
            gold_addr.append(row["human_address_form"].strip())
            rule_addr.append(str(row.get("rule_address_form", "")).strip())
        if row.get("human_first_error_source", "").strip() != "":
            gold_err.append(row["human_first_error_source"].strip())
            judge_err.append(pred.first_error_source)

    multi_units = [
        list(ann_map.values()) for ann_map in by_sample_annotators.values() if len(ann_map) >= 2
    ]
    inter_annotator_alpha = krippendorffs_alpha(multi_units) if multi_units else None

    report: dict[str, Any] = {
        "n_annotated_rows": len(rows),
        "n_multi_annotated_items": len(multi_units),
        "inter_annotator_krippendorff_alpha": inter_annotator_alpha,
        "task_success_vs_rule": {
            "cohens_kappa": cohens_kappa(gold_success, rule_success),
            "krippendorffs_alpha": krippendorffs_alpha(
                list(zip(gold_success, rule_success, strict=True))
            ),
            "confusion_matrix": confusion_matrix(gold_success, rule_success),
        },
        "task_success_vs_judge": {
            "cohens_kappa": cohens_kappa(gold_success, judge_success),
            "confusion_matrix": confusion_matrix(gold_success, judge_success),
        },
        "script_ok_vs_rule": {
            "n": len(gold_script),
            "cohens_kappa": cohens_kappa(gold_script, rule_script),
            "confusion_matrix": confusion_matrix(gold_script, rule_script),
        },
        "address_form_vs_rule": {
            "n": len(gold_addr),
            "cohens_kappa": cohens_kappa(gold_addr, rule_addr),
            "confusion_matrix": confusion_matrix(gold_addr, rule_addr),
        },
        "first_error_source_vs_judge": {
            "n": len(gold_err),
            "cohens_kappa": cohens_kappa(gold_err, judge_err),
            "confusion_matrix": confusion_matrix(gold_err, judge_err),
        },
    }

    target_json = out_json or (results_dir() / "calibration_report.json")
    target_json.parent.mkdir(parents=True, exist_ok=True)
    target_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if out_md is not None:
        md_lines = [
            "# BanglaTau Judge Calibration Report\n",
            f"- Annotated rows: **{len(rows)}**",
            f"- Multi-annotator items: **{len(multi_units)}** "
            f"(Krippendorff's α = `{inter_annotator_alpha}`)\n",
            "| Metric | N | Cohen's κ |",
            "|---|---:|---:|",
            f"| Task success (Rule vs Human) | {len(gold_success)} | {report['task_success_vs_rule']['cohens_kappa']:.4f} |",
            f"| Script fidelity (Rule vs Human) | {len(gold_script)} | {report['script_ok_vs_rule']['cohens_kappa']:.4f} |",
            f"| Address form (Rule vs Human) | {len(gold_addr)} | {report['address_form_vs_rule']['cohens_kappa']:.4f} |",
            f"| First error attribution (Judge vs Human) | {len(gold_err)} | {report['first_error_source_vs_judge']['cohens_kappa']:.4f} |",
            "",
        ]
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text("\n".join(md_lines), encoding="utf-8")

    return report

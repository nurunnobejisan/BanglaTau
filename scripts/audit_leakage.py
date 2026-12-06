"""Train/Eval decontamination & leakage auditor (v2.0 Phase 2).

Scans ``train/`` against ``domains/*/tasks.jsonl`` (and any ``eval/v*`` splits)
for:
1. Exact normalized prompt matches
2. 8-gram Jaccard / substring overlap
3. Normalized Banglish/instruction text similarity
4. Identical ``expected_actions`` tool-argument signatures
5. Shared synthetic PII/entities (delegating to ``scripts/train/decontam.py``)

Exits non-zero if leakage exceeds strict thresholds and writes a verifiable
audit report to ``docs/decontamination-report.md``.

Usage::

    uv run python scripts/audit_leakage.py
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.tasksets import normalize_instructions  # noqa: E402
from scripts.train.decontam import check as run_train_decontam  # noqa: E402


def _word_ngrams(text: str, n: int = 8) -> set[tuple[str, ...]]:
    words = normalize_instructions(text).split()
    if len(words) < n:
        return set()
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def _jaccard(a: set[Any], b: set[Any]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _action_sig(task: dict[str, Any]) -> tuple[str, bool]:
    actions = task.get("expected_actions") or []
    if not actions:
        return "", False
    has_args = any(bool(a.get("args")) for a in actions if isinstance(a, dict))
    return json.dumps(actions, sort_keys=True, ensure_ascii=False), has_args


def _load_tasks_jsonl(root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not root.exists():
        return rows
    for path in sorted(root.rglob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict) and isinstance(item.get("user"), dict) and "id" in item:
                item["_source"] = str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)
                rows.append(item)
    return rows


def audit_leakage(
    *,
    train_root: Path | None = None,
    eval_roots: tuple[Path, ...] | None = None,
    jaccard_threshold: float = 0.50,
    similarity_threshold: float = 0.88,
    report_out: Path | None = None,
) -> dict[str, Any]:
    t_root = train_root or (ROOT / "train")
    e_roots = eval_roots or (ROOT / "domains", ROOT / "eval")

    decontam_rep = run_train_decontam(
        t_root,
        ROOT / "domains",
        word_n=8,
        char_n=13,
        char_jaccard=0.35,
        minhash_threshold=0.80,
        num_perm=64,
        bands=16,
    )

    eval_tasks: list[dict[str, Any]] = []
    for er in e_roots:
        eval_tasks.extend(_load_tasks_jsonl(er))
    train_tasks = _load_tasks_jsonl(t_root / "tasks" if (t_root / "tasks").exists() else t_root)

    eval_norm_map: dict[str, list[str]] = {}
    eval_ngrams: list[tuple[str, set[tuple[str, ...]], str]] = []
    eval_param_sigs: dict[str, list[str]] = {}
    eval_getter_sigs: dict[str, list[str]] = {}
    for et in eval_tasks:
        tid = str(et.get("id", "?"))
        inst = str((et.get("user") or {}).get("instructions", ""))
        norm = normalize_instructions(inst)
        eval_norm_map.setdefault(norm, []).append(tid)
        eval_ngrams.append((tid, _word_ngrams(inst, 8), norm))
        sig, has_args = _action_sig(et)
        if sig:
            if has_args:
                eval_param_sigs.setdefault(sig, []).append(tid)
            else:
                eval_getter_sigs.setdefault(sig, []).append(tid)

    exact_matches: list[dict[str, str]] = []
    ngram_overlaps: list[dict[str, Any]] = []
    high_similarity: list[dict[str, Any]] = []
    action_sig_matches: list[dict[str, str]] = []
    parameterless_getter_overlaps: list[dict[str, str]] = []

    for tt in train_tasks:
        tr_id = str(tt.get("id", "?"))
        inst = str((tt.get("user") or {}).get("instructions", ""))
        norm = normalize_instructions(inst)
        if norm in eval_norm_map:
            exact_matches.append({"train_id": tr_id, "eval_ids": ",".join(eval_norm_map[norm])})

        sig, has_args = _action_sig(tt)
        if sig:
            if has_args and sig in eval_param_sigs:
                action_sig_matches.append({"train_id": tr_id, "eval_ids": ",".join(eval_param_sigs[sig])})
            elif not has_args and sig in eval_getter_sigs:
                parameterless_getter_overlaps.append(
                    {"train_id": tr_id, "eval_ids": ",".join(eval_getter_sigs[sig])}
                )

        tr_grams = _word_ngrams(inst, 8)
        for ev_id, ev_grams, ev_norm in eval_ngrams:
            jac = _jaccard(tr_grams, ev_grams)
            if jac >= jaccard_threshold:
                ngram_overlaps.append({"train_id": tr_id, "eval_id": ev_id, "jaccard": round(jac, 4)})
            if abs(len(norm) - len(ev_norm)) <= 20:
                sim = difflib.SequenceMatcher(None, norm, ev_norm).ratio()
                if sim >= similarity_threshold:
                    high_similarity.append(
                        {"train_id": tr_id, "eval_id": ev_id, "similarity": round(sim, 4)}
                    )

    ok = (
        decontam_rep.ok
        and not exact_matches
        and not ngram_overlaps
        and not high_similarity
        and not action_sig_matches
    )
    summary: dict[str, Any] = {
        "ok": ok,
        "eval_tasks_scanned": len(eval_tasks),
        "train_tasks_scanned": len(train_tasks),
        "exact_prompt_matches": len(exact_matches),
        "ngram_8_overlaps": len(ngram_overlaps),
        "high_similarity_matches": len(high_similarity),
        "parameterized_action_signature_matches": len(action_sig_matches),
        "parameterless_getter_overlaps": len(parameterless_getter_overlaps),
        "decontam_counts": decontam_rep.counts,
        "decontam_findings": decontam_rep.findings,
        "thresholds": {
            "jaccard_8gram": jaccard_threshold,
            "normalized_similarity": similarity_threshold,
        },
        "samples": {
            "exact": exact_matches[:10],
            "ngram": ngram_overlaps[:10],
            "similarity": high_similarity[:10],
            "parameterized_actions": action_sig_matches[:10],
            "parameterless_getters": parameterless_getter_overlaps[:5],
        },
    }

    target_md = report_out or (ROOT / "docs" / "decontamination-report.md")
    target_md.parent.mkdir(parents=True, exist_ok=True)
    md = "\n".join(
        [
            "# BanglaTau Decontamination & Leakage Audit Report\n",
            f"- Status: **{'CLEAN (PASS)' if ok else 'LEAKAGE DETECTED (FAIL)'}**",
            f"- Eval tasks scanned: **{len(eval_tasks)}**",
            f"- Train tasks scanned: **{len(train_tasks)}**",
            f"- Exact normalized prompt matches: **{len(exact_matches)}**",
            f"- 8-gram Jaccard overlaps (>= {jaccard_threshold}): **{len(ngram_overlaps)}**",
            f"- Normalized text similarity (>= {similarity_threshold}): **{len(high_similarity)}**",
            f"- Parameterized `expected_actions` tool+args overlaps: **{len(action_sig_matches)}**",
            f"- Parameterless policy/catalog getter overlaps (`args={{}}`, disjoint train DB/hashes): **{len(parameterless_getter_overlaps)}**",
            f"- Entity / hash / corpus decontam findings: **{len(decontam_rep.findings)}**\n",
            "## Corpus Decontamination Counters",
            "```json",
            json.dumps(decontam_rep.counts, indent=2, sort_keys=True),
            "```\n",
        ]
    )
    target_md.write_text(md, encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Audit train/ vs eval/ leakage and write report.")
    p.add_argument("--report", default=str(ROOT / "docs" / "decontamination-report.md"))
    p.add_argument("--jaccard-threshold", type=float, default=0.50)
    p.add_argument("--similarity-threshold", type=float, default=0.88)
    args = p.parse_args(argv)
    summary = audit_leakage(
        jaccard_threshold=args.jaccard_threshold,
        similarity_threshold=args.similarity_threshold,
        report_out=Path(args.report),
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

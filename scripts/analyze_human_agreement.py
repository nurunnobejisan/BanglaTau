"""Human-vs-automated agreement. No data -> null + pending, never invented zeros."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

DIMS = ("language_quality", "register_appropriateness", "policy_compliance", "task_success")


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def pass_fail(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "Pass" if value else "Fail"
    if isinstance(value, (int, float)):
        return "Pass" if value == 1 else "Fail"
    s = str(value).strip().lower()
    if s in {"pass", "p", "1", "true"}:
        return "Pass"
    if s in {"fail", "f", "0", "false"}:
        return "Fail"
    return None


def kappa(a: list, b: list) -> float | None:
    if not a or len(a) != len(b):
        return None
    n = len(a)
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    cats = set(a) | set(b)
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return None if abs(1 - pe) < 1e-12 and po < 1 else round((po - pe) / (1 - pe) if abs(1 - pe) >= 1e-12 else 1.0, 4)


def krippendorff(items: list[list]) -> float | None:
    values = [v for item in items for v in item if v is not None]
    if len(values) < 2:
        return None
    cats = sorted(set(values), key=str)
    idx = {c: i for i, c in enumerate(cats)}
    co = [[0] * len(cats) for _ in cats]
    for item in items:
        present = [(idx[v]) for v in item if v is not None]
        for i, ca in enumerate(present):
            for cb in present[i + 1 :]:
                co[ca][cb] += 1
                co[cb][ca] += 1
    n = sum(sum(row) for row in co)
    if not n:
        return None
    do = sum(co[i][j] for i in range(len(cats)) for j in range(len(cats)) if i != j) / n
    marginal = [sum(row) for row in co]
    de = sum(marginal[i] * marginal[j] for i in range(len(cats)) for j in range(len(cats)) if i != j) / (n * n)
    return None if abs(1 - de) < 1e-12 and do < 1 else round(1 - do / de if abs(1 - de) >= 1e-12 else 1.0, 4)


def confusion(human: list, auto: list) -> dict:
    labels = ("Pass", "Fail")
    mat = {h: dict.fromkeys(labels, 0) for h in labels}
    pairs = []
    for h, a in zip(human, auto, strict=True):
        if h in labels and a in labels:
            mat[h][a] += 1
            pairs.append((h, a))
    tp = mat["Pass"]["Pass"]
    fp = mat["Fail"]["Pass"]
    fn = mat["Pass"]["Fail"]
    tn = mat["Fail"]["Fail"]
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else None
    return {"confusion": mat, "n": len(pairs), "tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision, "recall": recall, "f1": f1}


def reward(record: dict):
    score = record.get("score") or {}
    return score.get("reward", record.get("reward"))


def policy_auto(record: dict):
    score = record.get("score") or {}
    return not bool(score.get("forbidden_called", record.get("forbidden_called", [])))


def load_mapping(path: Path) -> dict:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {x["conversation_id"]: x for x in data.get("items", [])}


def load_automated(artifacts_dir: Path, mapping: dict) -> dict:
    out = {}
    for cid, m in mapping.items():
        source = Path(m.get("source_file", ""))
        if not source.exists():
            source = artifacts_dir / source.name
        records = load_jsonl(source) if source.exists() else []
        rec = records[m.get("record_index", 0)] if records and m.get("record_index", 0) < len(records) else {}
        out[cid] = {"mapping": m, "record": rec}
    if out:
        return out
    # Fallback only for explicit unmapped simple artifacts.
    for path in artifacts_dir.rglob("*.jsonl"):
        for rec in load_jsonl(path):
            cid = rec.get("conversation_id") or rec.get("task_id")
            if cid:
                out[str(cid)] = {"mapping": {}, "record": rec}
    return out


def analyze(ratings: list[dict], automated: dict) -> dict:
    by_cid = defaultdict(list)
    for r in ratings:
        cid = r.get("conversation_id") or r.get("id")
        if cid:
            by_cid[str(cid)].append(r)
    shared = []
    for cid, rs in by_cid.items():
        a = next((r for r in rs if r.get("annotator") == "annotator_a"), None)
        b = next((r for r in rs if r.get("annotator") == "annotator_b"), None)
        if a and b:
            shared.append((cid, a, b))
    iaa = {}
    for dim in DIMS:
        pairs = [(a.get(dim), b.get(dim)) for _, a, b in shared if a.get(dim) is not None and b.get(dim) is not None]
        iaa[dim] = {
            "n_shared": len(pairs),
            "exact_agreement_pct": round(100 * sum(x == y for x, y in pairs) / len(pairs), 2) if pairs else None,
            "cohens_kappa": kappa([x for x, _ in pairs], [y for _, y in pairs]) if pairs else None,
            "krippendorff_alpha": krippendorff(pairs) if pairs else None,
            "status": "measured" if pairs else "pending_reviewer_data",
        }
    aligned = []
    examples = []
    for cid, rs in by_cid.items():
        auto = automated.get(cid)
        if not auto:
            continue
        rec = auto["record"]
        for human in rs:
            row = {
                "conversation_id": cid,
                "domain": human.get("domain") or (auto["mapping"].get("domain")),
                "condition": human.get("condition") or (auto["mapping"].get("condition")),
                "annotator": human.get("annotator"),
                "human_task_success": pass_fail(human.get("task_success")),
                "human_policy_compliance": pass_fail(human.get("policy_compliance")),
                "auto_reward": pass_fail(reward(rec)),
                "auto_policy_compliance": pass_fail(policy_auto(rec)),
                "auto_failure_labels": (rec.get("score") or {}).get("failure_labels", rec.get("failure_labels", [])),
                "human_task_success_reason": human.get("task_success_reason"),
                "human_policy_compliance_reason": human.get("policy_compliance_reason"),
                "human_language_quality": human.get("language_quality"),
                "human_register_appropriateness": human.get("register_appropriateness"),
            }
            aligned.append(row)
            if row["human_task_success"] != row["auto_reward"] or row["human_policy_compliance"] != row["auto_policy_compliance"]:
                examples.append(row)
    task = confusion([x["human_task_success"] for x in aligned], [x["auto_reward"] for x in aligned])
    policy = confusion([x["human_policy_compliance"] for x in aligned], [x["auto_policy_compliance"] for x in aligned])
    return {
        "schema": "banglatau.human-vs-auto-agreement/v6",
        "n_human_ratings": len(ratings),
        "n_annotators": len({r.get("annotator") for r in ratings if r.get("annotator")}),
        "n_shared_items": len(shared),
        "n_aligned": len(aligned),
        "inter_annotator_agreement": iaa,
        "human_vs_automated": {
            "task_success_vs_auto_reward": task,
            "policy_compliance_vs_auto_policy": policy,
            "status": "measured" if aligned else "pending_reviewer_data",
        },
        "disagreement_examples": examples[:20],
        "known_limitations": [
            "No synthetic human labels; unmeasured values are null/pending.",
            "Human-vs-auto agreement is measured only on model-blind sampled conversations with real reviewer ratings.",
            "Automated reward checks DB/outputs/forbidden actions; it can miss language nuance and Banglish validity.",
            "Register scoring depends on native Bangla reviewers; tui/tumi/apni edge cases require human adjudication.",
            "infra_error trials are excluded from model-ability conclusions and tracked separately.",
        ],
    }


def render_md(report: dict) -> str:
    lines = ["# Human Validation Report", "", "## Status", f"- Ratings: {report['n_human_ratings']}", f"- Shared dual-annotator items: {report['n_shared_items']}", f"- Human-vs-auto pairs: {report['n_aligned']}", "", "Unmeasured values are `null` / pending; no synthetic human labels.", "", "## Inter-annotator agreement", "", "| Dimension | N | Exact % | Cohen kappa | Krippendorff alpha |", "|---|---:|---:|---:|---:|"]
    for dim, v in report["inter_annotator_agreement"].items():
        lines.append(f"| {dim} | {v['n_shared']} | {v['exact_agreement_pct']} | {v['cohens_kappa']} | {v['krippendorff_alpha']} |")
    lines += ["", "## Human vs automated", "", "```json", json.dumps(report["human_vs_automated"], ensure_ascii=False, indent=2), "```", "", "## Concrete disagreement examples", ""]
    for ex in report["disagreement_examples"][:10]:
        lines.append(f"- `{ex['conversation_id']}`: human task={ex['human_task_success']} auto={ex['auto_reward']}; human policy={ex['human_policy_compliance']} auto_policy={ex['auto_policy_compliance']}; reason={ex.get('human_task_success_reason') or ex.get('human_policy_compliance_reason') or 'none'}")
    if not report["disagreement_examples"]:
        lines.append("- pending reviewer data / no measured disagreements")
    lines += ["", "## Known Limitations", *[f"- {x}" for x in report["known_limitations"]], ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ratings", default="results/audits/human_ratings.jsonl")
    p.add_argument("--artifacts-dir", default="results/runs/v6_baseline")
    p.add_argument("--mapping", default="results/audits/human_eval_blind_mapping.json")
    p.add_argument("--out-json", default="results/audits/human_vs_auto_agreement.json")
    p.add_argument("--out-md", default="docs/HUMAN_VALIDATION_REPORT.md")
    args = p.parse_args(argv)
    artifacts_dir = Path(args.artifacts_dir)
    automated = load_automated(artifacts_dir, load_mapping(Path(args.mapping)))
    report = analyze(load_jsonl(Path(args.ratings)), automated)
    out_json = Path(args.out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out_md = Path(args.out_md)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(render_md(report), encoding="utf-8")
    print(json.dumps({"n_ratings": report["n_human_ratings"], "n_aligned": report["n_aligned"], "out_json": str(out_json), "out_md": str(out_md)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

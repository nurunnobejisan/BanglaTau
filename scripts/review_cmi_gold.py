#!/usr/bin/env python3
"""Interactive CMI gold review/adjudication CLI (zero external deps).

This tool is for a NATIVE BANGLA REVIEWER. It never fabricates labels.
It saves progress incrementally after every decision.

Usage:
  uv run python scripts/review_cmi_gold.py --reviewer <name>
  uv run python scripts/review_cmi_gold.py --reviewer <name> --only-unreviewed
  uv run python scripts/review_cmi_gold.py --status
  uv run python scripts/review_cmi_gold.py --finalize --reviewer <name>

Labels per token: bn | en | mixed | other | univ
Row decisions: accept (keep current token labels), edit (relabel tokens),
               skip (leave unreviewed), dispute (mark disputed + note).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "tests" / "data" / "cmi_gold.jsonl"
MANIFEST_PATH = ROOT / "tests" / "data" / "cmi_gold.manifest.json"
VALID_LABELS = {"bn", "en", "mixed", "other", "univ"}


def load_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise SystemExit(f"{path}:{i}: invalid JSON: {e}") from e
    return rows


def save_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    tmp = path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp.replace(path)


def is_reviewed(row: dict[str, Any]) -> bool:
    # A row is reviewed only when a human reviewer explicitly marked it.
    v = row.get("reviewed")
    if v is True:
        return bool(str(row.get("reviewed_by", "")).strip())
    return False


def row_status(row: dict[str, Any]) -> str:
    if row.get("disputed"):
        return "disputed"
    if is_reviewed(row):
        return "reviewed"
    return "unreviewed"


def token_table(row: dict[str, Any]) -> str:
    toks = row.get("tokens") or []
    lines = []
    for i, t in enumerate(toks, 1):
        tok = str(t.get("token", ""))
        lab = str(t.get("label", "?"))
        lines.append(f"  [{i:>2}] {tok:<20} {lab}")
    return "\n".join(lines) if lines else "  (no tokens)"


def print_row(row: dict[str, Any], idx: int, total: int) -> None:
    print("\n" + "=" * 72)
    print(f"[{idx}/{total}] id={row.get('id')}  category={row.get('category')}  status={row_status(row)}")
    print(f"text: {row.get('text')}")
    print("tokens:")
    print(token_table(row))
    if row.get("reviewed_by"):
        print(f"reviewed_by: {row.get('reviewed_by')}  at={row.get('reviewed_at','')}")
    if row.get("notes"):
        print(f"notes: {row.get('notes')}")
    if row.get("adjudication"):
        print(f"adjudication: {row.get('adjudication')}")
    if row.get("disputed"):
        print("DISPUTED: yes")


def prompt(msg: str) -> str:
    try:
        return input(msg)
    except EOFError:
        return "q"


def relabel_tokens(row: dict[str, Any]) -> bool:
    toks = row.get("tokens") or []
    if not toks:
        print("No tokens to relabel.")
        return False
    print("Enter token relabels as: index=label (e.g. 3=bn 4=mixed).")
    print(f"Valid labels: {', '.join(sorted(VALID_LABELS))}")
    print("Leave blank to cancel edit.")
    raw = prompt("relabel> ").strip()
    if not raw:
        print("Edit cancelled.")
        return False
    changes = 0
    for part in raw.replace(",", " ").split():
        if "=" not in part:
            print(f"  skip '{part}' (expected index=label)")
            continue
        i_s, lab = part.split("=", 1)
        try:
            i = int(i_s)
        except ValueError:
            print(f"  bad index '{i_s}'")
            continue
        lab = lab.strip().lower()
        if lab not in VALID_LABELS:
            print(f"  bad label '{lab}'")
            continue
        if i < 1 or i > len(toks):
            print(f"  index out of range: {i}")
            continue
        old = toks[i - 1].get("label")
        toks[i - 1]["label"] = lab
        toks[i - 1]["label_was"] = old
        changes += 1
        print(f"  [{i}] {toks[i-1].get('token')}: {old} -> {lab}")
    if changes == 0:
        print("No changes applied.")
        return False
    row["tokens"] = toks
    return True


def cmd_status(rows: list[dict[str, Any]]) -> int:
    total = len(rows)
    reviewed = [r for r in rows if is_reviewed(r)]
    unreviewed = [r for r in rows if not is_reviewed(r)]
    disputed = [r for r in rows if r.get("disputed")]
    cats = Counter(r.get("category") for r in rows)
    rev_cats = Counter(r.get("category") for r in reviewed)
    print(f"total:      {total}")
    print(f"reviewed:   {len(reviewed)}")
    print(f"unreviewed: {len(unreviewed)}")
    print(f"disputed:   {len(disputed)}")
    print("by_category_total:", dict(sorted(cats.items())))
    print("by_category_reviewed:", dict(sorted(rev_cats.items())))
    # show disagreements if dual labels exist
    disagreements = 0
    dual = 0
    for r in rows:
        labels_a = r.get("labels_reviewer_a")
        labels_b = r.get("labels_reviewer_b")
        if isinstance(labels_a, list) and isinstance(labels_b, list):
            dual += 1
            if labels_a != labels_b:
                disagreements += 1
    print(f"dual_labeled: {dual}")
    print(f"dual_label_disagreements: {disagreements}")
    return 0


def finalize(rows: list[dict[str, Any]], reviewer: str, path: Path) -> int:
    unreviewed = [r for r in rows if not is_reviewed(r)]
    if unreviewed:
        print(f"ERROR: cannot finalize — {len(unreviewed)} unreviewed rows remain:")
        for r in unreviewed[:10]:
            print(f"  - {r.get('id')} ({r.get('category')})")
        if len(unreviewed) > 10:
            print(f"  ... and {len(unreviewed)-10} more")
        return 2
    # agreement: only where two independent reviewers labeled the same row
    dual = []
    for r in rows:
        a = r.get("labels_reviewer_a")
        b = r.get("labels_reviewer_b")
        if isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and a:
            dual.append((a, b))
    n_tokens = sum(len(a) for a, _ in dual)
    agree = sum(1 for a, b in dual for x, y in zip(a, b, strict=False) if x == y)
    pct = (agree / n_tokens * 100.0) if n_tokens else None
    # Cohen's kappa over token labels
    kappa = None
    if n_tokens:
        labels = sorted(VALID_LABELS)
        n = n_tokens
        # observed agreement
        po = agree / n
        # expected agreement
        ca: Counter[str] = Counter()
        cb: Counter[str] = Counter()
        for a, b in dual:
            ca.update(a)
            cb.update(b)
        pe = sum((ca.get(lbl, 0) / n) * (cb.get(lbl, 0) / n) for lbl in labels)
        kappa = (po - pe) / (1 - pe) if (1 - pe) else 1.0

    data = path.read_bytes()
    manifest = {
        "file": str(path.relative_to(ROOT)),
        "sha256": hashlib.sha256(data).hexdigest(),
        "total_rows": len(rows),
        "reviewed_rows": len(rows),
        "unreviewed_rows": 0,
        "disputed_rows": sum(1 for r in rows if r.get("disputed")),
        "dual_labeled_rows": len(dual),
        "token_agreement_pct": round(pct, 4) if pct is not None else None,
        "cohen_kappa": round(kappa, 6) if kappa is not None else None,
        "finalized_at": datetime.now(timezone.utc).isoformat(),
        "finalized_by": reviewer,
        "note": "Agreement metrics computed only over rows with labels_reviewer_a/labels_reviewer_b. If no dual labels exist, agreement is null (not fabricated).",
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"\nWrote {MANIFEST_PATH}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--file", default=str(DEFAULT_PATH), help="Path to cmi_gold.jsonl")
    ap.add_argument("--reviewer", default="", help="Reviewer name/id (required for review/finalize)")
    ap.add_argument("--status", action="store_true", help="Print counts and exit")
    ap.add_argument("--finalize", action="store_true", help="Compute agreement + write manifest (blocks if unreviewed remain)")
    ap.add_argument("--only-unreviewed", action="store_true", help="Show only unreviewed/disputed rows")
    ap.add_argument("--only-disputed", action="store_true", help="Show only disputed rows")
    args = ap.parse_args()

    path = Path(args.file)
    if not path.exists():
        print(f"ERROR: not found: {path}", file=sys.stderr)
        return 2
    rows = load_rows(path)

    if args.status:
        return cmd_status(rows)

    if args.finalize:
        reviewer = args.reviewer.strip()
        if not reviewer:
            print("ERROR: --finalize requires --reviewer <name>", file=sys.stderr)
            return 2
        return finalize(rows, reviewer, path)

    reviewer = args.reviewer.strip()
    if not reviewer:
        print("ERROR: review mode requires --reviewer <name> (or use --status)", file=sys.stderr)
        return 2

    # Select rows
    indices = list(range(len(rows)))
    if args.only_disputed:
        indices = [i for i in indices if rows[i].get("disputed")]
    elif args.only_unreviewed:
        indices = [i for i in indices if not is_reviewed(rows[i]) or rows[i].get("disputed")]
    if not indices:
        print("No rows match the selected filter.")
        return cmd_status(rows)

    print(f"Loaded {len(rows)} rows from {path}")
    print(f"Reviewing {len(indices)} rows as reviewer='{reviewer}'.")
    print("Commands: [a]ccept  [e]dit-labels  [d]ispute  [n]ote  [s]kip  [q]uit")
    print("Accept/edit marks the row reviewed by you. Skip leaves it unreviewed.")

    for pos, i in enumerate(indices, 1):
        row = rows[i]
        while True:
            print_row(row, pos, len(indices))
            cmd = prompt("action [a/e/d/n/s/q]> ").strip().lower()
            if cmd in ("q", "quit"):
                save_rows(path, rows)
                print(f"\nSaved progress to {path}")
                return cmd_status(rows)
            if cmd in ("s", "skip", ""):
                print("skipped (no change)")
                break
            if cmd in ("n", "note"):
                note = prompt("note> ").strip()
                if note:
                    existing = str(row.get("notes") or "").strip()
                    row["notes"] = (existing + " | " + note).strip(" |") if existing else note
                    save_rows(path, rows)
                    print("note saved.")
                continue
            if cmd in ("d", "dispute"):
                row["disputed"] = True
                note = prompt("dispute note (why)> ").strip()
                if note:
                    row["adjudication"] = note
                row["reviewed"] = False
                row["reviewed_by"] = ""
                row["reviewed_at"] = ""
                save_rows(path, rows)
                print("marked disputed (unreviewed) and saved.")
                break
            if cmd in ("e", "edit"):
                changed = relabel_tokens(row)
                if not changed:
                    continue
                # fall through to confirm accept after edit
                confirm = prompt("accept edited labels? [y/n]> ").strip().lower()
                if confirm != "y":
                    print("edit not accepted; reloading row from last saved state is not automatic — use skip to abandon or re-edit.")
                    continue
                row["reviewed"] = True
                row["reviewed_by"] = reviewer
                row["reviewed_at"] = datetime.now(timezone.utc).isoformat()
                row["disputed"] = False
                save_rows(path, rows)
                print("edited + accepted + saved.")
                break
            if cmd in ("a", "accept"):
                # Record reviewer acceptance of current labels.
                row["reviewed"] = True
                row["reviewed_by"] = reviewer
                row["reviewed_at"] = datetime.now(timezone.utc).isoformat()
                row["disputed"] = False
                # Keep a snapshot for potential dual-label agreement later.
                labels = [str(t.get("label")) for t in (row.get("tokens") or [])]
                if not row.get("labels_reviewer_a"):
                    row["labels_reviewer_a"] = labels
                    row["reviewer_a"] = reviewer
                elif row.get("reviewer_a") != reviewer and not row.get("labels_reviewer_b"):
                    row["labels_reviewer_b"] = labels
                    row["reviewer_b"] = reviewer
                save_rows(path, rows)
                print("accepted + saved.")
                break
            print("Unknown command. Use a/e/d/n/s/q.")

    save_rows(path, rows)
    print(f"\nSaved progress to {path}")
    return cmd_status(rows)


if __name__ == "__main__":
    raise SystemExit(main())

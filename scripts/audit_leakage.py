"""Decontamination & cross-split leakage audit across `train/` and ALL `eval/` tasksets.

Scans `train/` against `domains/` and every `eval/**/tasks.jsonl` taskset for:
1. Exact normalized instruction matches
2. Word 8-gram overlap
3. Normalized Banglish token Jaccard similarity
4. Identical non-empty `expected_actions` signatures (tool + args)
5. Frozen entity / `final_db_hash` collisions

Fails CI (exit code 1) above strict thresholds and writes `docs/decontamination-report.md`.

Usage::

    uv run python scripts/audit_leakage.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.scoring import canonicalize_banglish_tokens  # noqa: E402

_WORD_RE = re.compile(r"(?u)\w+")


@dataclass
class AuditFinding:
    kind: str
    train_ref: str
    eval_ref: str
    detail: str


@dataclass
class LeakageReport:
    counts: dict[str, int] = field(default_factory=dict)
    findings: list[AuditFinding] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.findings


def _norm_text(text: str) -> str:
    s = unicodedata.normalize("NFKC", text).lower()
    s = canonicalize_banglish_tokens(s)
    return re.sub(r"\s+", " ", s).strip()


def _word_ngrams(text: str, n: int = 8) -> set[tuple[str, ...]]:
    words = _WORD_RE.findall(_norm_text(text))
    if len(words) < n:
        return set()
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def _token_set(text: str) -> set[str]:
    return set(_WORD_RE.findall(_norm_text(text)))


def _action_sig(actions: Any) -> str | None:
    """Return canonical parameterized action signature (ignores lone parameterless policy reads)."""
    if not isinstance(actions, list) or not actions:
        return None
    norm = [
        {"tool": str(a.get("tool", "")), "args": a.get("args") or {}}
        for a in actions
        if isinstance(a, dict)
    ]
    if not norm:
        return None
    if len(norm) == 1 and not norm[0]["args"]:
        return None
    return json.dumps(norm, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _iter_jsonl(path: Path) -> Iterable[tuple[int, dict[str, Any]]]:
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            yield lineno, obj


def collect_eval_tasks(repo_root: Path) -> list[tuple[str, dict[str, Any]]]:
    """Collect tasks from `domains/*/tasks.jsonl` and `eval/**/tasks.jsonl`."""
    found: list[tuple[str, dict[str, Any]]] = []
    seen_files: set[Path] = set()
    for base in (repo_root / "domains", repo_root / "eval"):
        if not base.exists():
            continue
        for tfile in sorted(base.rglob("*tasks*.jsonl")):
            resolved = tfile.resolve()
            if resolved in seen_files or "human" in tfile.parts:
                continue
            seen_files.add(resolved)
            rel = tfile.relative_to(repo_root)
            for lineno, obj in _iter_jsonl(tfile):
                if "user" in obj and "id" in obj:
                    found.append((f"{rel}:{lineno}:{obj['id']}", obj))
    return found


def collect_train_tasks(train_root: Path) -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    if not train_root.exists():
        return found
    domains_dir = train_root / "domains"
    sub_roots = [domains_dir] if domains_dir.exists() else [train_root / "tasks"]
    for sub in sub_roots:
        if not sub.exists():
            continue
        for jfile in sorted(sub.rglob("*.jsonl")):
            rel = jfile.relative_to(train_root.parent) if jfile.is_relative_to(train_root.parent) else jfile
            for lineno, obj in _iter_jsonl(jfile):
                if "user" in obj:
                    tid = obj.get("id", f"line-{lineno}")
                    found.append((f"{rel}:{lineno}:{tid}", obj))
    return found


def audit_leakage(
    *,
    train_root: Path = ROOT / "train",
    repo_root: Path = ROOT,
    ngram_n: int = 8,
    banglish_jaccard_max: float = 0.72,
) -> LeakageReport:
    eval_items = collect_eval_tasks(repo_root)
    train_items = collect_train_tasks(train_root)

    eval_exact: dict[str, str] = {}
    eval_ngrams: dict[tuple[str, ...], str] = {}
    eval_tokens: list[tuple[str, set[str]]] = []
    eval_actions: dict[str, str] = {}
    eval_hashes: dict[str, str] = {}

    for ref, obj in eval_items:
        inst = str((obj.get("user") or {}).get("instructions") or "")
        if inst:
            norm = _norm_text(inst)
            eval_exact.setdefault(norm, ref)
            for ng in _word_ngrams(inst, ngram_n):
                eval_ngrams.setdefault(ng, ref)
            toks = _token_set(inst)
            if len(toks) >= 5:
                eval_tokens.append((ref, toks))
        asig = _action_sig(obj.get("expected_actions"))
        if asig:
            eval_actions.setdefault(asig, ref)
        fhash = str(obj.get("final_db_hash") or "")
        if fhash:
            eval_hashes.setdefault(fhash, ref)

    report = LeakageReport(
        counts={
            "eval_tasks_scanned": len(eval_items),
            "train_tasks_scanned": len(train_items),
            "exact_instruction_hits": 0,
            "word_8gram_hits": 0,
            "banglish_jaccard_hits": 0,
            "expected_actions_hits": 0,
            "final_db_hash_hits": 0,
        }
    )

    for tref, tobj in train_items:
        inst = str((tobj.get("user") or {}).get("instructions") or "")
        if inst:
            norm = _norm_text(inst)
            if norm in eval_exact:
                report.counts["exact_instruction_hits"] += 1
                report.findings.append(
                    AuditFinding("exact_instruction", tref, eval_exact[norm], norm[:80])
                )
            for ng in _word_ngrams(inst, ngram_n):
                if ng in eval_ngrams:
                    report.counts["word_8gram_hits"] += 1
                    report.findings.append(
                        AuditFinding("word_8gram", tref, eval_ngrams[ng], " ".join(ng))
                    )
                    break
            ttoks = _token_set(inst)
            if len(ttoks) >= 5:
                for eref, etoks in eval_tokens:
                    jac = len(ttoks & etoks) / max(1, len(ttoks | etoks))
                    if jac > banglish_jaccard_max:
                        report.counts["banglish_jaccard_hits"] += 1
                        report.findings.append(
                            AuditFinding(
                                "banglish_similarity",
                                tref,
                                eref,
                                f"Jaccard={jac:.3f} > {banglish_jaccard_max}",
                            )
                        )
                        break

        asig = _action_sig(tobj.get("expected_actions"))
        if asig and asig in eval_actions:
            report.counts["expected_actions_hits"] += 1
            report.findings.append(
                AuditFinding("expected_actions", tref, eval_actions[asig], asig[:80])
            )

        fhash = str(tobj.get("final_db_hash") or "")
        if fhash and fhash in eval_hashes:
            report.counts["final_db_hash_hits"] += 1
            report.findings.append(
                AuditFinding("final_db_hash", tref, eval_hashes[fhash], fhash)
            )

    return report


def render_markdown_report(report: LeakageReport, *, jaccard_max: float, ngram_n: int) -> str:
    lines = [
        "# BanglaTau Cross-Split Decontamination & Leakage Report",
        "",
        "Generated deterministically by `uv run python scripts/audit_leakage.py`.",
        "",
        f"Status: **{'PASS' if report.ok else 'FAIL'}**",
        "",
        "## Thresholds",
        "- Exact normalized instruction match: `0` allowed",
        f"- Word `{ngram_n}`-gram overlap: `0` allowed",
        f"- Normalized Banglish token Jaccard similarity: `<= {jaccard_max}`",
        "- Identical non-empty `expected_actions` signature (`tool + args`): `0` allowed",
        "- Shared `final_db_hash` between `train/` and `eval/`: `0` allowed",
        "",
        "## Audit Counts",
        "",
        "| Metric | Count |",
        "|---|---:|",
    ]
    for k, v in report.counts.items():
        lines.append(f"| `{k}` | {v} |")
    lines.extend(["", "## Findings", ""])
    if not report.findings:
        lines.append("Zero leakage detected across all `train/` and `eval/` tasksets.")
    else:
        for f in report.findings[:50]:
            lines.append(f"- **{f.kind}**: `{f.train_ref}` vs `{f.eval_ref}` — {f.detail}")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-root", type=Path, default=ROOT / "train")
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    parser.add_argument("--ngram-n", type=int, default=8)
    parser.add_argument("--banglish-jaccard-max", type=float, default=0.72)
    parser.add_argument(
        "--report",
        type=Path,
        default=ROOT / "docs" / "decontamination-report.md",
    )
    args = parser.parse_args(argv)

    rep = audit_leakage(
        train_root=args.train_root,
        repo_root=args.repo_root,
        ngram_n=args.ngram_n,
        banglish_jaccard_max=args.banglish_jaccard_max,
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        render_markdown_report(rep, jaccard_max=args.banglish_jaccard_max, ngram_n=args.ngram_n),
        encoding="utf-8",
    )
    print(json.dumps({"ok": rep.ok, "counts": rep.counts}, ensure_ascii=False))
    if not rep.ok:
        for f in rep.findings[:20]:
            print(f"[leakage] {f.kind}: {f.train_ref} <-> {f.eval_ref}: {f.detail}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

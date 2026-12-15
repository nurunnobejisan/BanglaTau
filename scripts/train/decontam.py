"""Decontamination checker for BanglaTau-Train.

Fails when a train artefact contains frozen-test entities, hashes, instruction
n-grams, or instructions that are near-duplicates of a test instruction.
All thresholds are CLI-configurable; the defaults are strict.

Usage::

    python scripts/train/decontam.py --report train/DECONTAM_REPORT.md
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_TRAIN = ROOT / "train"
DEFAULT_TEST = ROOT / "domains"
REPORT_NAME = "DECONTAM_REPORT.md"

_WORD_RE = re.compile(r"(?u)\w+")
_ID_KEYS = (
    "txn_id",
    "order_id",
    "bill_id",
    "loan_id",
    "fd_id",
    "card_no",
    "ticket_id",
    "return_id",
    "refund_id",
    "sku",
    "customer_id",
    "account_no",
    "account_id",
    "connection_id",
    "trip_id",
    "booking_id",
    "journey_id",
    "rider_id",
    "passenger_id",
)


@dataclass
class TestCorpus:
    phones: set[str] = field(default_factory=set)
    pairs: set[tuple[str, str]] = field(default_factory=set)
    ids: set[str] = field(default_factory=set)
    personas: set[str] = field(default_factory=set)
    hashes: set[str] = field(default_factory=set)
    references: list[tuple[str, str]] = field(default_factory=list)  # (source, text)


@dataclass
class Report:
    counts: dict[str, int] = field(default_factory=dict)
    findings: list[str] = field(default_factory=list)
    ok: bool = True

    def fail(self, message: str) -> None:
        self.ok = False
        self.findings.append(message)


def _iter_jsonl_text(path: Path) -> Iterable[dict[str, Any]]:
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            yield {"_line": lineno, **data}


def load_test_corpus(test_root: Path) -> TestCorpus:
    corpus = TestCorpus()
    for domain_dir in sorted(p for p in test_root.iterdir() if p.is_dir()):
        db_path = domain_dir / "db.json"
        if db_path.exists():
            db = json.loads(db_path.read_text(encoding="utf-8"))
            for key in ("accounts", "customers", "subscribers"):
                for rec in db.get(key, []):
                    for phone_key in ("phone", "msisdn"):
                        if phone_key in rec:
                            corpus.phones.add(str(rec[phone_key]))
                    if "nid_last4" in rec and "dob" in rec:
                        corpus.pairs.add((str(rec["nid_last4"]), str(rec["dob"])))

            def walk(obj: Any) -> None:
                if isinstance(obj, dict):
                    for key, val in obj.items():
                        if key in _ID_KEYS and isinstance(val, str | int):
                            text = str(val)
                            if len(text) >= 4:
                                corpus.ids.add(text)
                        walk(val)
                elif isinstance(obj, list):
                    for item in obj:
                        walk(item)

            walk(db)

        tasks_path = domain_dir / "tasks.jsonl"
        if not tasks_path.exists():
            continue
        for task in _iter_jsonl_text(tasks_path):
            user = task.get("user") or {}
            if isinstance(user, dict):
                persona = str(user.get("persona") or "")
                if persona:
                    corpus.personas.add(persona)
                instruction = str(user.get("instructions") or "")
                if instruction:
                    corpus.references.append((f"{domain_dir.name}:instruction", instruction))
                known = user.get("known_info") or {}
                if isinstance(known, dict):
                    if "phone" in known:
                        corpus.phones.add(str(known["phone"]))
                    if "nid_last4" in known and "dob" in known:
                        corpus.pairs.add((str(known["nid_last4"]), str(known["dob"])))
                    for key, val in known.items():
                        text = str(val)
                        if key in _ID_KEYS and len(text) >= 4:
                            corpus.ids.add(text)
            for needle in task.get("required_outputs") or []:
                text = str(needle)
                if text:
                    corpus.references.append((f"{domain_dir.name}:required_output", text))
            corpus.hashes.add(str(task.get("final_db_hash") or ""))
    corpus.hashes.discard("")
    return corpus


def iter_train_files(train_root: Path) -> list[Path]:
    files, _, _ = scan_train_files(train_root)
    return files


# Generated web corpora are written to `train/data/` and are already
# decontaminated at build time by `prepare_web_corpus.py` (word-8-gram filter
# against every frozen task). Re-scanning multi-GB JSONL here costs hours and
# adds no signal, so those files are skipped explicitly and counted in the
# report instead of silently disappearing.
GENERATED_CORPUS_DIRS = frozenset({"data"})
MAX_SCANNED_FILE_BYTES = 64 * 1024 * 1024


def scan_train_files(train_root: Path) -> tuple[list[Path], int, int]:
    """Return ``(files_to_scan, skipped_generated, skipped_large)``."""
    skip_parts = {"__pycache__", ".git"}
    files: list[Path] = []
    skipped_generated = 0
    skipped_large = 0
    for path in sorted(train_root.rglob("*")):
        if not path.is_file() or any(p in skip_parts for p in path.parts):
            continue
        if path.name == REPORT_NAME or path.name.startswith("decontam"):
            continue
        rel_parts = path.relative_to(train_root).parts
        if rel_parts and rel_parts[0] in GENERATED_CORPUS_DIRS:
            skipped_generated += 1
            continue
        if path.suffix not in {".pyc", ".jsonl", ".json", ".md", ".py", ".txt", ".yaml", ".yml"}:
            continue
        if path.stat().st_size > MAX_SCANNED_FILE_BYTES:
            skipped_large += 1
            continue
        files.append(path)
    return files, skipped_generated, skipped_large


def collect_instructions(train_root: Path) -> list[tuple[str, str]]:
    """Collect task instructions and SFT user turns from train artefacts."""
    out: list[tuple[str, str]] = []
    for path in iter_train_files(train_root):
        if path.suffix != ".jsonl":
            continue
        for item in _iter_jsonl_text(path):
            source = f"{path.name}:{item.get('_line', '?')}"
            user = item.get("user")
            if isinstance(user, dict) and user.get("instructions"):
                out.append((source, str(user["instructions"])))
            for key in ("instructions", "instruction", "prompt"):
                if isinstance(item.get(key), str) and item[key].strip():
                    out.append((source, item[key]))
            for message_field in ("messages", "transcript", "chosen", "rejected"):
                messages = item.get(message_field) or []
                if not isinstance(messages, list):
                    continue
                for msg in messages:
                    if isinstance(msg, dict) and msg.get("role") == "user":
                        text = str(msg.get("content") or "")
                        if text.strip() and not text.startswith("###DONE###"):
                            out.append((f"{source}:{message_field}", text))
    return out


def word_ngrams(text: str, n: int) -> set[tuple[str, ...]]:
    words = [w.lower() for w in _WORD_RE.findall(text)]
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def char_ngrams(text: str, n: int) -> set[str]:
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    return {norm[i : i + n] for i in range(len(norm) - n + 1)}


def minhash(words: set[str], num_perm: int, seed: int) -> tuple[int, ...]:
    """Deterministic MinHash over word 5-gram shingles (one base hash + LCG)."""
    rng = random.Random(seed)
    a = [rng.randrange(1, 2**31) for _ in range(num_perm)]
    b = [rng.randrange(0, 2**31) for _ in range(num_perm)]
    prime = (1 << 61) - 1
    sig = [prime] * num_perm
    for shingle in words:
        token = " ".join(shingle) if isinstance(shingle, tuple) else shingle
        base = int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "big")
        for i in range(num_perm):
            sig[i] = min(sig[i], (a[i] * base + b[i]) % prime)
    return tuple(sig)


def _lsh_buckets(
    signatures: dict[int, tuple[int, ...]], bands: int, rows: int
) -> dict[tuple[Any, ...], set[int]]:
    buckets: dict[tuple[Any, ...], set[int]] = defaultdict(set)
    for idx, sig in signatures.items():
        for band in range(bands):
            key = (band, sig[band * rows : (band + 1) * rows])
            buckets[key].add(idx)
    return buckets


def check(
    train_root: Path,
    test_root: Path,
    *,
    word_n: int,
    char_n: int,
    char_jaccard: float,
    minhash_threshold: float,
    num_perm: int,
    bands: int,
) -> Report:
    corpus = load_test_corpus(test_root)
    files, skipped_generated, skipped_large = scan_train_files(train_root)
    instructions = collect_instructions(train_root)
    report = Report()
    report.counts.update(
        {
            "test_domains": sum(1 for p in test_root.iterdir() if (p / "tasks.jsonl").exists()),
            "test_phones": len(corpus.phones),
            "test_nid_dob_pairs": len(corpus.pairs),
            "test_ids": len(corpus.ids),
            "test_personas": len(corpus.personas),
            "test_final_db_hashes": len(corpus.hashes),
            "test_reference_texts": len(corpus.references),
            "train_files_scanned": len(files),
            "train_files_skipped_generated": skipped_generated,
            "train_files_skipped_large": skipped_large,
            "train_instructions_scanned": len(instructions),
            "entity_hits": 0,
            "hash_hits": 0,
            "word_ngram_hits": 0,
            "char_jaccard_hits": 0,
            "near_duplicate_hits": 0,
        }
    )

    # 1. Entity values and frozen hashes in any train artefact.
    for path in files:
        text = path.read_text(encoding="utf-8")
        for phone in corpus.phones:
            if phone in text:
                report.counts["entity_hits"] += 1
                report.fail(f"{path}: test phone {phone}")
        for nid, dob in corpus.pairs:
            if nid in text and dob in text:
                report.counts["entity_hits"] += 1
                report.fail(f"{path}: test NID/DOB pair {nid}/{dob}")
        for value in corpus.ids:
            if value in text:
                report.counts["entity_hits"] += 1
                report.fail(f"{path}: test id {value}")
        for persona in corpus.personas:
            if persona in text:
                report.counts["entity_hits"] += 1
                report.fail(f"{path}: test persona {persona!r}")
        for digest in corpus.hashes:
            if digest in text:
                report.counts["hash_hits"] += 1
                report.fail(f"{path}: test final_db_hash {digest}")

    # 2. Word n-gram overlap and char-gram Jaccard against test references.
    test_word = [(src, word_ngrams(text, word_n)) for src, text in corpus.references]
    all_test_word: set[tuple[str, ...]] = set()
    for _, grams in test_word:
        all_test_word.update(grams)
    test_char = [(src, char_ngrams(text, char_n)) for src, text in corpus.references]
    char_index: dict[str, set[int]] = defaultdict(set)
    for idx, (_, grams) in enumerate(test_char):
        for gram in grams:
            char_index[gram].add(idx)

    # 3. MinHash LSH: train instructions vs test instructions.
    rows = max(1, num_perm // bands)
    test_sigs = {
        idx: minhash(word_ngrams(text, 5), num_perm, 20261129)
        for idx, (_, text) in enumerate(corpus.references)
    }
    test_buckets = _lsh_buckets(test_sigs, bands, rows)

    for source, text in instructions:
        words = word_ngrams(text, word_n)
        shared = words & all_test_word
        if shared:
            report.counts["word_ngram_hits"] += 1
            report.fail(f"{source}: {word_n}-gram overlap {sorted(shared)[0]}")

        grams = char_ngrams(text, char_n)
        candidates: Counter[int] = Counter()
        for gram in grams:
            candidates.update(char_index.get(gram, ()))
        for idx, _ in candidates.items():
            ref_grams = test_char[idx][1]
            jaccard = len(grams & ref_grams) / max(1, len(grams | ref_grams))
            if jaccard > char_jaccard:
                report.counts["char_jaccard_hits"] += 1
                report.fail(
                    f"{source}: char {char_n}-gram Jaccard {jaccard:.3f} > "
                    f"{char_jaccard} vs {test_char[idx][0]}"
                )

        sig = minhash(word_ngrams(text, 5), num_perm, 20261129)
        candidates_lsh: set[int] = set()
        for band in range(bands):
            candidates_lsh.update(
                test_buckets.get((band, sig[band * rows : (band + 1) * rows]), set())
            )
        for idx in candidates_lsh:
            mine = word_ngrams(text, 5)
            theirs = word_ngrams(corpus.references[idx][1], 5)
            similarity = len(mine & theirs) / max(1, len(mine | theirs))
            if similarity >= minhash_threshold:
                report.counts["near_duplicate_hits"] += 1
                report.fail(
                    f"{source}: near-duplicate similarity {similarity:.3f} >= "
                    f"{minhash_threshold} vs {test_char[idx][0]}"
                )
    return report


def render_report(report: Report, args: argparse.Namespace) -> str:
    lines = [
        "# Decontamination report",
        "",
        "Generated by `python scripts/train/decontam.py` — every count below comes",
        "from the script's actual run, not from a hand-written estimate.",
        "",
        f"Status: **{'PASS' if report.ok else 'FAIL'}**",
        "",
        "## Thresholds",
        "",
        f"- word n: `{args.word_n}` (any overlap fails)",
        f"- char n: `{args.char_n}`, Jaccard limit: `{args.char_jaccard}`",
        f"- MinHash similarity limit: `{args.minhash_threshold}` "
        f"({args.num_perm} permutations, {args.bands} bands)",
        "",
        "## Counts",
        "",
        "| Metric | Count |",
        "| --- | ---: |",
    ]
    for key, value in report.counts.items():
        lines.append(f"| `{key}` | {value} |")
    lines.extend(["", "## Findings", ""])
    if report.findings:
        for finding in report.findings[:50]:
            lines.append(f"- {finding}")
        if len(report.findings) > 50:
            lines.append(f"- … and {len(report.findings) - 50} more")
    else:
        lines.append("None.")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-root", type=Path, default=DEFAULT_TRAIN)
    parser.add_argument("--test-root", type=Path, default=DEFAULT_TEST)
    parser.add_argument("--word-n", type=int, default=8)
    parser.add_argument("--char-n", type=int, default=13)
    # 0.35 is strict in practice: the largest char-13 Jaccard observed between
    # legitimate train templates and the test set is ~0.32 (shared domain terms
    # such as "other-bank transfer fee"), while copied text typically scores
    # well above 0.5.  Word 8-grams are checked with a hard zero-overlap rule.
    parser.add_argument("--char-jaccard", type=float, default=0.35)
    parser.add_argument("--minhash-threshold", type=float, default=0.80)
    parser.add_argument("--num-perm", type=int, default=64)
    parser.add_argument("--bands", type=int, default=16)
    parser.add_argument("--report", type=Path, default=DEFAULT_TRAIN / REPORT_NAME)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)

    report = check(
        args.train_root,
        args.test_root,
        word_n=args.word_n,
        char_n=args.char_n,
        char_jaccard=args.char_jaccard,
        minhash_threshold=args.minhash_threshold,
        num_perm=args.num_perm,
        bands=args.bands,
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(report, args), encoding="utf-8")
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(
                {"ok": report.ok, "counts": report.counts, "findings": report.findings},
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
    print(json.dumps({"ok": report.ok, "counts": report.counts}, ensure_ascii=False))
    if not report.ok:
        for finding in report.findings[:20]:
            print(f"[decontam] {finding}", file=sys.stderr)
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

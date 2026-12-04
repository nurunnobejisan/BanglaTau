#!/usr/bin/env python3
"""Held-out data-leakage audit for ``BanglaTau-Train`` against taskset v5.0.

The audit answers one question with a hard boolean: *does any train artefact
(``train/tasks``, ``train/sft``, ``train/dpo``, ``train/domains``) overlap the
held-out evaluation taskset?* It checks, in one deterministic offline pass:

1. exact task-id overlap;
2. exact (canonicalised) instruction overlap;
3. near-duplicate instructions --- word 8-gram overlap, character 13-gram
   Jaccard > 0.35, MinHash (64 perm) > 0.8, and normalised edit similarity
   >= 0.9 after transliteration normalisation;
4. database seed/state overlap --- identical DB files, ``final_db_hash``
   intersections, and seeded-identifier collisions;
5. tool-call sequence overlap for ``expected_actions`` --- value-level overlap
   counts as leakage, while structural shape (same tool + argument keys) is
   reported as informational because train and eval share the same APIs.

Thresholds default to the ones already used by ``scripts/train/decontam.py``
(word 8 / char 13 / Jaccard 0.35 / MinHash 0.8) so the two reports agree; the
edit-similarity check is additive.

Output: ``results/audits/leakage_audit_report.json`` with
``"leakage_detected": bool``. The report never contains invented numbers: if an
input is absent it records ``"status": "missing"``.

Usage::

    uv run python scripts/audit_train_leakage.py
    uv run python scripts/audit_train_leakage.py --taskset-version v5.0 \\
        --out results/audits/leakage_audit_report.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.audit_common import (  # noqa: E402
    REPO_ROOT,
    canonical_text,
    char_ngrams,
    edit_similarity,
    iter_jsonl,
    jaccard,
    load_eval_tasks,
    load_json,
    load_taskset_manifest,
    may_compare_edit_similarity,
    minhash_signature,
    minhash_similarity,
    relpath,
    sha256_file,
    sha256_file_hex,
    sha256_text,
    word_ngrams,
    write_json,
)

DEFAULT_OUT = REPO_ROOT / "results" / "audits" / "leakage_audit_report.json"
EVAL_DOMAINS = ("bank", "fcommerce", "mfs", "telecom")
ID_KEYS = (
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
    "phone",
    "msisdn",
    "email",
    "nid",
    "nid_last4",
    "passport_no",
    "tin",
)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _as_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------- #
# Corpus loading
# --------------------------------------------------------------------------- #
def load_train_tasks(train_root: Path) -> list[dict[str, Any]]:
    """Return every task-level train row (``train/tasks/*.jsonl``)."""
    tasks: list[dict[str, Any]] = []
    tasks_dir = train_root / "tasks"
    if not tasks_dir.is_dir():
        return tasks
    for path in sorted(tasks_dir.glob("*.jsonl")):
        for row in iter_jsonl(path):
            row.pop("_line", None)
            row["_source_file"] = relpath(path)
            tasks.append(row)
    return tasks


def _message_user_turns(messages: Any) -> Iterable[str]:
    if not isinstance(messages, list):
        return
    for message in messages:
        if isinstance(message, dict) and message.get("role") == "user":
            content = str(message.get("content") or "").strip()
            if content and not content.startswith("###DONE###"):
                yield content


def load_train_instructions(train_root: Path) -> dict[str, dict[str, Any]]:
    """Return canonical -> {text, sources, task_ids} for every train user turn.

    Deduplicated on the folded canonical form so repeated SFT/DPO variants do
    not multiply the comparison cost; raw text is retained for exact checks.
    """
    index: dict[str, dict[str, Any]] = {}

    def add(text: str, source: str, task_id: str | None) -> None:
        text = text.strip()
        if not text:
            return
        key = canonical_text(text)
        entry = index.setdefault(key, {"text": text, "sources": [], "task_ids": []})
        if len(entry["sources"]) < 8:
            entry["sources"].append(source)
        if task_id and task_id not in entry["task_ids"]:
            entry["task_ids"].append(task_id)

    tasks_dir = train_root / "tasks"
    for path in sorted(tasks_dir.glob("*.jsonl")) if tasks_dir.is_dir() else []:
        for row in iter_jsonl(path):
            user = row.get("user")
            if isinstance(user, dict) and isinstance(user.get("instructions"), str):
                add(user["instructions"], f"{path.name}:{row.get('_line', '?')}", row.get("id"))

    sft_dir = train_root / "sft"
    for path in sorted(sft_dir.glob("*.jsonl")) if sft_dir.is_dir() else []:
        for row in iter_jsonl(path):
            for turn in _message_user_turns(row.get("messages")):
                add(turn, f"sft/{path.name}:{row.get('_line', '?')}", row.get("task_id"))

    dpo_path = train_root / "dpo" / "pairs.jsonl"
    if dpo_path.is_file():
        for row in iter_jsonl(dpo_path):
            for field in ("chosen", "rejected"):
                for turn in _message_user_turns(row.get(field)):
                    add(turn, f"dpo: pairs.jsonl:{row.get('_line', '?')}", row.get("task_id"))
    return index


def collect_identifiers(db: Any) -> dict[str, set[str]]:
    """Recursively collect seeded identifiers from a DB document by key."""
    found: dict[str, set[str]] = defaultdict(set)

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key in ID_KEYS and isinstance(value, str | int):
                    text = str(value).strip()
                    if len(text) >= 5:
                        found[key].add(text)
                walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(db)
    return found


def load_db_identifiers(root: Path, domains: Iterable[str]) -> dict[str, dict[str, set[str]]]:
    """Return domain -> {id_key -> values} for every ``domains/<name>/db.json``."""
    out: dict[str, dict[str, set[str]]] = {}
    for domain in domains:
        path = root / domain / "db.json"
        data = load_json(path)
        if isinstance(data, dict):
            out[domain] = collect_identifiers(data)
    return out


def normalize_action_sequence(
    task: dict[str, Any], *, include_values: bool = False
) -> tuple[Any, ...]:
    """Return ``expected_actions`` as a normalised sequence.

    With ``include_values=False`` only the tool name and sorted argument *keys*
    are kept: that is API shape, and train/eval are expected to share it because
    they expose the same domain tools. With ``include_values=True`` the
    canonicalised argument *values* are included too, which is the actual
    leakage signal (same tool called with the same grounded entities).
    """
    sequence: list[Any] = []
    actions = task.get("expected_actions") or []
    if not isinstance(actions, list):
        return ()
    for action in actions:
        if not isinstance(action, dict):
            continue
        tool = str(action.get("tool") or "")
        args = action.get("args")
        if isinstance(args, dict):
            keys = tuple(sorted(str(k) for k in args))
            values = (
                tuple(f"{key}={canonical_text(str(args[key]))}" for key in sorted(args))
                if include_values and args
                else ()
            )
            # A zero-argument call (e.g. ``get_charges()``) has no grounded
            # value, so it stays structural even in value mode. Only calls that
            # actually carry an argument value can signal value-level reuse.
            if values:
                sequence.append((tool, keys, values))
                continue
            sequence.append((tool, keys))
        else:
            sequence.append((tool, ()))
    return tuple(sequence)


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #
def audit(
    *,
    taskset_version: str = "v5.0",
    train_root: Path = REPO_ROOT / "train",
    word_n: int = 8,
    char_n: int = 13,
    char_jaccard: float = 0.35,
    minhash_threshold: float = 0.8,
    edit_threshold: float = 0.9,
    num_perm: int = 64,
    max_samples: int = 25,
) -> dict[str, Any]:
    """Run the full leakage audit and return the report dict."""
    started = time.monotonic()
    manifest = load_taskset_manifest(taskset_version)
    eval_tasks = load_eval_tasks(taskset_version)
    eval_by_id: dict[str, dict[str, Any]] = {
        str(task.get("id")): task for task in eval_tasks if task.get("id")
    }
    eval_instructions: list[dict[str, Any]] = []
    for task in eval_tasks:
        user = task.get("user") if isinstance(task.get("user"), dict) else {}
        text = str(user.get("instructions") or "").strip()
        if not text:
            continue
        eval_instructions.append(
            {
                "id": str(task.get("id")),
                "text": text,
                "canonical": canonical_text(text),
                "canonical_raw": canonical_text(text, fold_transliteration=False),
                "word_ngrams": word_ngrams(text, word_n),
                "char_ngrams": char_ngrams(text, char_n),
                "blocking": word_ngrams(text, 4),
                "minhash": minhash_signature(word_ngrams(text, 5), num_perm=num_perm),
            }
        )

    train_tasks = load_train_tasks(train_root)
    train_instructions = load_train_instructions(train_root)

    report: dict[str, Any] = {
        "schema": "banglatau-leakage-audit/v1",
        "generated_at": _now(),
        "eval_taskset_version": taskset_version,
        "eval_taskset_fingerprint_sha256": manifest.get("condition_fingerprint_sha256"),
        "taskset_manifest_sha256": sha256_file(
            REPO_ROOT / "banglatau" / "tasksets" / taskset_version / "manifest.json"
        ),
        "thresholds": {
            "word_ngram_n": word_n,
            "char_ngram_n": char_n,
            "char_jaccard_max": char_jaccard,
            "minhash_num_perm": num_perm,
            "minhash_max": minhash_threshold,
            "edit_similarity_max": edit_threshold,
        },
        "corpora": {
            "eval_tasks": len(eval_tasks),
            "eval_domains": sorted({str(t.get("domain")) for t in eval_tasks if t.get("domain")}),
            "train_task_rows": len(train_tasks),
            "train_instruction_variants": len(train_instructions),
            "train_root": relpath(train_root),
        },
        "checks": {},
        "leakage_detected": False,
    }

    if not train_tasks and not train_instructions:
        report["status"] = "no_train_artifacts"
        report["verdict"] = "NOT_APPLICABLE: no BanglaTau-Train artefacts found"
        report["elapsed_s"] = round(time.monotonic() - started, 2)
        return report
    report["status"] = "audited"

    # 1. Task-id overlap ----------------------------------------------------
    train_ids = {str(t.get("id")) for t in train_tasks if t.get("id")}
    sft_ids = {
        str(row.get("task_id"))
        for path in sorted((train_root / "sft").glob("*.jsonl"))
        for row in iter_jsonl(path)
        if row.get("task_id")
    }
    dpo_ids = {
        str(row.get("task_id"))
        for row in iter_jsonl(train_root / "dpo" / "pairs.jsonl")
        if row.get("task_id")
    } if (train_root / "dpo" / "pairs.jsonl").is_file() else set()
    id_hits = sorted((train_ids | sft_ids | dpo_ids) & set(eval_by_id))
    report["checks"]["task_id_overlap"] = {
        "hits": id_hits[:max_samples],
        "hit_count": len(id_hits),
        "train_task_ids": len(train_ids),
        "sft_task_ids": len(sft_ids),
        "dpo_task_ids": len(dpo_ids),
    }

    # 2. Exact instruction overlap -----------------------------------------
    eval_exact: dict[str, set[str]] = defaultdict(set)
    for entry in eval_instructions:
        eval_exact[entry["canonical_raw"]].add(entry["id"])
    exact_hits: list[dict[str, Any]] = []
    for entry in train_instructions.values():
        key = canonical_text(entry["text"], fold_transliteration=False)
        matched = eval_exact.get(key)
        if matched:
            exact_hits.append(
                {
                    "train_sources": entry["sources"],
                    "train_task_ids": entry["task_ids"][:5],
                    "eval_ids": sorted(matched)[:5],
                }
            )
    report["checks"]["exact_instruction_overlap"] = {
        "hit_count": len(exact_hits),
        "hits": exact_hits[:max_samples],
    }

    # 3. Near-duplicate instructions ---------------------------------------
    postings: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for idx, entry in enumerate(eval_instructions):
        for shingle in entry["blocking"]:
            postings[shingle].append(idx)

    near_hits: list[dict[str, Any]] = []
    max_char_jaccard = 0.0
    max_minhash = 0.0
    max_edit = 0.0
    compared_edit = 0
    edit_capped = False
    for entry in train_instructions.values():
        candidate_ids: list[int] = []
        seen: set[int] = set()
        for shingle in word_ngrams(entry["text"], 4):
            for idx in postings.get(shingle, ()):
                if idx not in seen:
                    seen.add(idx)
                    candidate_ids.append(idx)
        candidate_ids = candidate_ids[:300]
        if not candidate_ids:
            continue
        train_word = word_ngrams(entry["text"], word_n)
        train_char = char_ngrams(entry["text"], char_n)
        train_minhash = minhash_signature(word_ngrams(entry["text"], 5), num_perm=num_perm)
        train_canonical = canonical_text(entry["text"])
        for idx in candidate_ids:
            eval_entry = eval_instructions[idx]
            word_overlap = len(train_word & eval_entry["word_ngrams"])
            char_score = jaccard(train_char, eval_entry["char_ngrams"])
            mh_score = minhash_similarity(train_minhash, eval_entry["minhash"])
            max_char_jaccard = max(max_char_jaccard, char_score)
            max_minhash = max(max_minhash, mh_score)
            edit_score = 0.0
            if may_compare_edit_similarity(compared_edit + 1):
                edit_score = edit_similarity(train_canonical, eval_entry["canonical"])
                compared_edit += 1
                max_edit = max(max_edit, edit_score)
            else:
                edit_capped = True
            triggered = (
                word_overlap > 0
                or char_score > char_jaccard
                or mh_score > minhash_threshold
                or edit_score >= edit_threshold
            )
            if triggered:
                near_hits.append(
                    {
                        "train_sources": entry["sources"],
                        "train_task_ids": entry["task_ids"][:5],
                        "eval_id": eval_entry["id"],
                        "word_ngram_overlap": word_overlap,
                        "char_jaccard": round(char_score, 4),
                        "minhash": round(mh_score, 4),
                        "edit_similarity": round(edit_score, 4),
                    }
                )
    near_hits.sort(
        key=lambda hit: (hit["edit_similarity"], hit["char_jaccard"], hit["minhash"]),
        reverse=True,
    )
    report["checks"]["near_duplicate_instructions"] = {
        "hit_count": len(near_hits),
        "max_char_jaccard": round(max_char_jaccard, 4),
        "max_minhash": round(max_minhash, 4),
        "max_edit_similarity": round(max_edit, 4),
        "edit_comparisons": compared_edit,
        "edit_cap_reached": edit_capped,
        "hits": near_hits[:max_samples],
    }

    # 4. Database seed/state overlap ---------------------------------------
    eval_db_ids = load_db_identifiers(REPO_ROOT / "domains", EVAL_DOMAINS)
    train_db_ids = load_db_identifiers(train_root / "domains", EVAL_DOMAINS)
    identical_db_files: list[dict[str, str]] = []
    for domain in EVAL_DOMAINS:
        eval_path = REPO_ROOT / "domains" / domain / "db.json"
        train_path = train_root / "domains" / domain / "db.json"
        if (
            eval_path.is_file()
            and train_path.is_file()
            and sha256_file_hex(eval_path) == sha256_file_hex(train_path)
        ):
            identical_db_files.append({"domain": domain, "sha256": sha256_file_hex(eval_path)})

    eval_final_hashes = {
        str(task.get("final_db_hash")): str(task.get("id"))
        for task in eval_tasks
        if task.get("final_db_hash")
    }
    final_hash_hits = [
        {"train_id": str(task.get("id")), "eval_id": eval_final_hashes[str(task["final_db_hash"])]}
        for task in train_tasks
        if task.get("final_db_hash") in eval_final_hashes
    ]

    eval_all_ids: dict[str, set[str]] = defaultdict(set)
    for domain_values in eval_db_ids.values():
        for key, values in domain_values.items():
            eval_all_ids[key] |= values
    identifier_hits: list[dict[str, Any]] = []
    identifier_by_key: dict[str, int] = {}
    for domain, by_key in train_db_ids.items():
        for key, values in by_key.items():
            overlap = values & eval_all_ids.get(key, set())
            if overlap:
                identifier_by_key[key] = identifier_by_key.get(key, 0) + len(overlap)
                identifier_hits.append(
                    {
                        "train_domain": domain,
                        "key": key,
                        "count": len(overlap),
                        "samples": sorted(overlap)[:5],
                    }
                )
    report["checks"]["db_seed_overlap"] = {
        "identical_db_files": identical_db_files,
        "final_db_hash_hits": final_hash_hits[:max_samples],
        "final_db_hash_hit_count": len(final_hash_hits),
        "identifier_hits": identifier_hits[:max_samples],
        "identifier_hit_count": sum(identifier_by_key.values()),
        "identifier_hits_by_key": dict(sorted(identifier_by_key.items())),
        "identifier_inventory": {
            "eval": sum(len(values) for by_key in eval_db_ids.values() for values in by_key.values()),
            "train": sum(len(values) for by_key in train_db_ids.values() for values in by_key.values()),
        },
    }

    # 5. Tool-call sequence overlap ----------------------------------------
    # Structural overlap (tool + arg keys) is expected because train and eval
    # share the domain APIs; only value-level overlap (same grounded args) is a
    # leakage signal.
    def has_values(sequence: tuple[Any, ...]) -> bool:
        return any(len(part) == 3 for part in sequence)

    def display_sequence(sequence: tuple[Any, ...]) -> list[dict[str, Any]]:
        rendered: list[dict[str, Any]] = []
        for part in sequence:
            tool, keys = part[0], part[1]
            entry: dict[str, Any] = {"tool": tool, "arg_keys": list(keys)}
            if len(part) == 3:
                entry["values"] = list(part[2])
            rendered.append(entry)
        return rendered

    structural_eval: dict[tuple[Any, ...], list[str]] = defaultdict(list)
    value_eval: dict[tuple[Any, ...], list[str]] = defaultdict(list)
    for task in eval_tasks:
        structural = normalize_action_sequence(task)
        valued = normalize_action_sequence(task, include_values=True)
        if structural:
            structural_eval[structural].append(str(task.get("id")))
        # Only a sequence with at least one grounded argument value is a
        # value-level comparison target; zero-arg-only sequences are shape.
        if valued and has_values(valued):
            value_eval[valued].append(str(task.get("id")))
    structural_hits = [
        {
            "train_id": str(task.get("id")),
            "eval_count": len(structural_eval[normalize_action_sequence(task)]),
        }
        for task in train_tasks
        if normalize_action_sequence(task) in structural_eval
    ]
    value_hits = [
        {
            "train_id": str(task.get("id")),
            "eval_ids": value_eval[normalize_action_sequence(task, include_values=True)][:5],
            "sequence": display_sequence(
                normalize_action_sequence(task, include_values=True)
            ),
        }
        for task in train_tasks
        if has_values(normalize_action_sequence(task, include_values=True))
        and normalize_action_sequence(task, include_values=True) in value_eval
    ]
    report["checks"]["tool_sequence_overlap"] = {
        "informational_structural_hit_count": len(structural_hits),
        "informational_note": (
            "structural overlap (same tool + arg keys) is expected: train and eval "
            "expose the same domain APIs, so this is NOT counted as leakage"
        ),
        "hit_count": len(value_hits),
        "hits": value_hits[:max_samples],
    }

    # Verdict ---------------------------------------------------------------
    hard_reasons: list[str] = []
    if id_hits:
        hard_reasons.append(f"task-id overlap ({len(id_hits)})")
    if exact_hits:
        hard_reasons.append(f"exact instruction overlap ({len(exact_hits)})")
    if near_hits:
        hard_reasons.append(f"near-duplicate instructions ({len(near_hits)})")
    if identical_db_files:
        hard_reasons.append(f"identical DB files ({len(identical_db_files)})")
    if final_hash_hits:
        hard_reasons.append(f"final_db_hash intersection ({len(final_hash_hits)})")
    if identifier_hits:
        hard_reasons.append(
            f"seeded-identifier overlap ({sum(identifier_by_key.values())})"
        )
    if value_hits:
        hard_reasons.append(f"value-level tool-sequence overlap ({len(value_hits)})")

    report["leakage_detected"] = bool(hard_reasons)
    report["verdict"] = (
        "LEAKAGE_DETECTED: " + "; ".join(hard_reasons)
        if hard_reasons
        else "PASS: no task-id, instruction, DB-seed or tool-sequence overlap above thresholds"
    )
    report["train_dataset_digest"] = _train_digest(train_root)
    report["train_dataset_version"] = _train_version(train_root)
    report["base_model_digest"] = _base_model_digest(train_root)
    report["eval_taskset_version"] = taskset_version
    report["leakage_audit_sha256"] = f"sha256:{sha256_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10))}"
    report["elapsed_s"] = round(time.monotonic() - started, 2)
    return report


def _train_digest(train_root: Path) -> str | None:
    """Return a stable digest over every train JSONL/JSON artefact."""
    if not train_root.is_dir():
        return None
    entries: list[str] = []
    for path in sorted(train_root.rglob("*")):
        if path.is_file() and path.suffix in {".json", ".jsonl"} and path.name != "decontam.json":
            entries.append(f"{path.relative_to(train_root)}:{sha256_file_hex(path)}")
    if not entries:
        return None
    return f"sha256:{sha256_text(chr(10).join(entries))}"


def _base_model_digest(train_root: Path) -> str | None:
    """Return the declared base-model identity/digest for the train artefacts."""
    path = train_root / "PROVENANCE.json"
    if not path.is_file():
        return None
    data = load_json(path)
    if not isinstance(data, dict):
        return None
    digest = data.get("base_model_digest")
    if isinstance(digest, str) and digest.strip():
        return digest.strip()
    base = data.get("base_model")
    return str(base) if base else None


def _train_version(train_root: Path) -> str:
    """Return the declared train dataset version, or 'unversioned'."""
    for name in ("PROVENANCE.json", "README.md"):
        path = train_root / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for token in text.split():
            cleaned = token.strip("\"',;()[]")
            if cleaned.startswith("v") and cleaned[1:2].isdigit() and len(cleaned) <= 12:
                return cleaned
    return "unversioned"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--taskset-version", default="v5.0")
    parser.add_argument("--train-root", type=Path, default=REPO_ROOT / "train")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--word-n", type=int, default=8)
    parser.add_argument("--char-n", type=int, default=13)
    parser.add_argument("--char-jaccard", type=float, default=0.35)
    parser.add_argument("--minhash-threshold", type=float, default=0.8)
    parser.add_argument("--edit-threshold", type=float, default=0.9)
    parser.add_argument("--num-perm", type=int, default=64)
    parser.add_argument("--max-samples", type=int, default=25)
    args = parser.parse_args(argv)

    report = audit(
        taskset_version=args.taskset_version,
        train_root=args.train_root,
        word_n=args.word_n,
        char_n=args.char_n,
        char_jaccard=args.char_jaccard,
        minhash_threshold=args.minhash_threshold,
        edit_threshold=args.edit_threshold,
        num_perm=args.num_perm,
        max_samples=args.max_samples,
    )
    write_json(args.out, report)
    print(json.dumps({k: report[k] for k in ("status", "leakage_detected", "verdict", "elapsed_s")}, indent=2))
    print(f"report: {args.out.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

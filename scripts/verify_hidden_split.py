"""Verify a hidden-split commitment against the local split and salt."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.defaults import LAUNCH_DOMAINS  # noqa: E402
from banglatau.domains import load_domain  # noqa: E402


def _commitment(task_ids: list[str]) -> str:
    payload = json.dumps(sorted(task_ids), ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _expected_selection(salt: bytes, count: int) -> list[str]:
    task_ids: list[str] = []
    for domain_name in LAUNCH_DOMAINS:
        task_ids.extend(task.id for task in load_domain(domain_name).tasks)
    ranked = sorted(
        set(task_ids),
        key=lambda task_id: hmac.new(salt, task_id.encode("utf-8"), hashlib.sha256).hexdigest(),
    )
    return sorted(ranked[:count])


def _valid_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", type=Path, default=ROOT / "eval" / "hidden" / "split.json")
    parser.add_argument(
        "--commitment", type=Path, default=ROOT / "eval" / "hidden" / "commitment.json"
    )
    parser.add_argument(
        "--salt-file", type=Path, default=ROOT / "eval" / "hidden" / "salt.txt"
    )
    args = parser.parse_args(argv)

    split = json.loads(args.split.read_text(encoding="utf-8"))
    commitment_doc = json.loads(args.commitment.read_text(encoding="utf-8"))
    salt = bytes.fromhex(args.salt_file.read_text(encoding="utf-8").strip())
    salt_hash = "sha256:" + hashlib.sha256(salt).hexdigest()

    errors: list[str] = []
    if len(salt) < 16:
        errors.append("salt is too short (expected at least 16 bytes)")
    if commitment_doc.get("salt_sha256") != salt_hash:
        errors.append("salt hash does not match commitment")
    raw_ids = split.get("task_ids")
    selected_ids: list[str] = []
    if not isinstance(raw_ids, list) or not all(isinstance(i, str) for i in raw_ids):
        errors.append("split task_ids must be a list of strings")
    else:
        selected_ids = list(raw_ids)
        if len(set(selected_ids)) != len(selected_ids):
            errors.append("split task_ids contain duplicates")
    actual = _commitment(selected_ids)
    if actual != commitment_doc.get("commitment"):
        errors.append(f"split commitment mismatch: {actual}")
    split_count = split.get("count")
    commitment_count = commitment_doc.get("count")
    if not _valid_count(split_count) or not _valid_count(commitment_count):
        errors.append("count must be a non-negative integer in both files")
    elif split_count != commitment_count:
        errors.append("count mismatch")
    if (
        _valid_count(commitment_count)
        and isinstance(commitment_count, int)
        and commitment_count != len(selected_ids)
    ):
        errors.append("count does not match number of selected task ids")
    if split.get("taskset") != commitment_doc.get("taskset"):
        errors.append("taskset mismatch")
    if (
        _valid_count(commitment_count)
        and isinstance(commitment_count, int)
        and _expected_selection(salt, commitment_count) != sorted(selected_ids)
    ):
        errors.append("selection does not match HMAC-SHA256(salt, task_id) ranking")

    if errors:
        print("FAIL")
        for error in errors:
            print(f"  - {error}")
        return 1
    print(f"OK: {commitment_doc['count']} tasks, {commitment_doc['commitment']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

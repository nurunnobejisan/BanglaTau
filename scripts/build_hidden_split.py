"""Create a sealed holdout selection with a public commitment.

The split is selected with HMAC-SHA256 over task ids and a secret salt. The
selected ids stay in a gitignored local file; only the commitment, count, and
salt hash are published. This makes the selection verifiable later without
revealing it during model development.

This is a *sealed selection over the public v1.0 core*, not a set of unseen
tasks. It reduces leaderboard overfitting; it does not remove the need for a
fresh hidden task set in a future release.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.defaults import LAUNCH_DOMAINS  # noqa: E402
from banglatau.domains import load_domain  # noqa: E402


def _core_task_ids() -> list[str]:
    ids: list[str] = []
    for domain_name in LAUNCH_DOMAINS:
        ids.extend(task.id for task in load_domain(domain_name).tasks)
    return sorted(set(ids))


def _select(task_ids: list[str], salt: bytes, count: int) -> list[str]:
    ranked = sorted(
        task_ids,
        key=lambda task_id: hmac.new(salt, task_id.encode("utf-8"), hashlib.sha256).hexdigest(),
    )
    return sorted(ranked[:count])


def _commitment(task_ids: list[str]) -> str:
    payload = json.dumps(sorted(task_ids), ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=48, help="holdout size (default: 48 = 25%%)")
    parser.add_argument(
        "--salt-file",
        type=Path,
        default=ROOT / "eval" / "hidden" / "salt.txt",
        help="secret salt file (created with 0600 if missing)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "eval" / "hidden",
        help="directory for split.json and commitment.json",
    )
    args = parser.parse_args(argv)

    task_ids = _core_task_ids()
    if not 1 <= args.count < len(task_ids):
        raise SystemExit(f"--count must be between 1 and {len(task_ids) - 1}")
    if args.salt_file.exists():
        salt = bytes.fromhex(args.salt_file.read_text(encoding="utf-8").strip())
        if len(salt) < 16:
            raise SystemExit("salt file is too short (expected at least 16 bytes of hex)")
    else:
        salt = secrets.token_bytes(32)
        args.salt_file.parent.mkdir(parents=True, exist_ok=True)
        args.salt_file.write_text(salt.hex() + "\n", encoding="utf-8")
        args.salt_file.chmod(0o600)
        print(f"created new secret salt at {args.salt_file} (do not commit)", file=sys.stderr)

    selected = _select(task_ids, salt, args.count)
    commitment = _commitment(selected)
    salt_hash = "sha256:" + hashlib.sha256(salt).hexdigest()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    split_path = args.out_dir / "split.json"
    commitment_path = args.out_dir / "commitment.json"
    split_path.write_text(
        json.dumps(
            {
                "taskset": "v1.0",
                "count": len(selected),
                "task_ids": selected,
                "secret": "keep this file private; commitment.json is public",
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    split_path.chmod(0o600)
    commitment_doc: dict[str, Any] = {
        "schema_version": 1,
        "taskset": "v1.0",
        "count": len(selected),
        "commitment": commitment,
        "salt_sha256": salt_hash,
        "selection": f"HMAC-SHA256(salt, task_id), lowest {len(selected)} hex, sorted ids",
        "created": datetime.now(timezone.utc).isoformat(),
        "note": (
            "Sealed holdout over the public v1.0 core. Publish this commitment "
            "before model selection; reveal the salt and split after the release."
        ),
    }
    commitment_path.write_text(
        json.dumps(commitment_doc, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "tasks": len(task_ids),
                "holdout": len(selected),
                "commitment": commitment,
                "split_file": str(split_path),
                "commitment_file": str(commitment_path),
                "salt_file": str(args.salt_file),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

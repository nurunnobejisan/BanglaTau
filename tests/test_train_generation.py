"""Phase 1 tests: frozen taskset integrity + deterministic train generation."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SCRIPTS_TRAIN = ROOT / "scripts" / "train"
if str(SCRIPTS_TRAIN) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_TRAIN))

import gen_train_tasks as gt  # noqa: E402
from banglatau.cli import main  # noqa: E402
from banglatau.hashing import db_hash  # noqa: E402
from banglatau.oracle import replay  # noqa: E402
from banglatau.realism.fingerprint import condition_fingerprint_sha256  # noqa: E402
from banglatau.schema import load_tasks  # noqa: E402
from banglatau.tasksets import load_manifest, sha256_file  # noqa: E402

TRAIN_DOMAINS = gt.DOMAINS
FROZEN_DOMAINS = ROOT / "domains"
DOMAIN_NAMES = gt.ALL_DOMAINS


def _frozen_entities() -> tuple[set[str], set[tuple[str, str]], set[str]]:
    phones: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    ids: set[str] = set()
    for domain_dir in sorted(p for p in FROZEN_DOMAINS.iterdir() if p.is_dir()):
        db_path = domain_dir / "db.json"
        if not db_path.exists():
            continue
        db = json.loads(db_path.read_text(encoding="utf-8"))
        for key in ("accounts", "customers", "subscribers"):
            for rec in db.get(key, []):
                if "phone" in rec:
                    phones.add(rec["phone"])
                if "msisdn" in rec:
                    phones.add(rec["msisdn"])
                if "nid_last4" in rec and "dob" in rec:
                    pairs.add((rec["nid_last4"], rec["dob"]))
        for key in (
            "transactions",
            "orders",
            "bills",
            "loans",
            "fixed_deposits",
            "cards",
            "tickets",
            "returns",
            "refunds",
            "products",
        ):
            for rec in db.get(key, []):
                for field in (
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
                ):
                    if field in rec:
                        ids.add(str(rec[field]))
    return phones, pairs, ids


def test_frozen_taskset_byte_identical() -> None:
    manifest = load_manifest("v1.0")
    assert manifest["total_tasks"] == 192
    assert condition_fingerprint_sha256() == manifest["condition_fingerprint_sha256"]
    for rel, expected in manifest["files"].items():
        assert sha256_file(ROOT / rel) == expected, f"frozen file changed: {rel}"


def test_default_oracle_still_192() -> None:
    assert main(["oracle", "--all"]) == 0


def test_oracle_root_covers_train_tasks() -> None:
    assert main(["oracle", "--root", str(ROOT / "train")]) == 0


def test_train_scale_balance_and_replay() -> None:
    stats = json.loads((gt.TASKS / "stats.json").read_text(encoding="utf-8"))
    assert stats["total_tasks"] >= 2450
    assert stats["trap_share"] >= 0.25
    total = 0
    for name in DOMAIN_NAMES:
        tasks = load_tasks(name, root=TRAIN_DOMAINS)
        expected = 520 if name in gt.IN_DOMAIN else 160
        assert len(tasks) == expected
        domain = gt.load_domain(name, root=TRAIN_DOMAINS)
        assert all(replay(t, domain).ok for t in tasks)
        traps = [t for t in tasks if ";trap=" in t.notes]
        assert len(traps) / len(tasks) >= 0.25
        assert {t.user.address_form for t in tasks} == {"tui", "tumi", "apni"}
        assert {t.user.noise for t in tasks} == {"low", "med", "high"}
        assert {t.user.script for t in tasks} == {"bangla", "mixed"}
        total += len(tasks)
    assert total == stats["total_tasks"]


def test_train_entities_disjoint_from_frozen() -> None:
    phones, pairs, ids = _frozen_entities()
    frozen_hashes = {
        t["final_db_hash"]
        for domain in FROZEN_DOMAINS.iterdir()
        if (domain / "tasks.jsonl").exists()
        for t in (json.loads(line) for line in (domain / "tasks.jsonl").read_text().splitlines())
    }
    for name in DOMAIN_NAMES:
        tasks = load_tasks(name, root=TRAIN_DOMAINS)
        for task in tasks:
            assert task.final_db_hash not in frozen_hashes
            for value in task.user.known_info.values():
                assert value not in phones
                assert value not in ids
            if task.user.known_info.get("nid") and task.user.known_info.get("dob"):
                pair = (task.user.known_info["nid"], task.user.known_info["dob"])
                assert pair not in pairs
            for action in task.expected_actions:
                for value in action.args.values():
                    assert str(value) not in phones
                    assert str(value) not in ids
        db = gt.load_domain(name, root=TRAIN_DOMAINS).db
        assert db_hash(db).startswith("sha256:")


def test_generator_is_deterministic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    domains_copy = tmp_path / "domains"
    shutil.copytree(
        TRAIN_DOMAINS, domains_copy, ignore=shutil.ignore_patterns("tasks.jsonl", "__pycache__")
    )
    tasks_out = tmp_path / "tasks"
    tasks_out.mkdir()
    monkeypatch.setattr(gt, "DOMAINS", domains_copy)
    monkeypatch.setattr(gt, "TASKS", tasks_out)

    first = gt.generate_domain("mfs", 6, 12345)[0]
    one = (tasks_out / "mfs.jsonl").read_bytes()
    second = gt.generate_domain("mfs", 6, 12345)[0]
    two = (tasks_out / "mfs.jsonl").read_bytes()
    assert one == two
    assert [t.model_dump() for t in first] == [t.model_dump() for t in second]


def test_builders_are_pure_functions() -> None:
    for builder in gt_scenario_builders().values():
        assert json.dumps(builder(), sort_keys=True) == json.dumps(builder(), sort_keys=True)


def gt_scenario_builders() -> dict[str, object]:
    sys.path.insert(0, str(SCRIPTS_TRAIN))
    import build_train_dbs as bld

    return bld.BUILDERS

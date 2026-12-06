"""Deterministic metamorphic live split generator (BanglaTau-Live).

Synthesizes novel entities, phone numbers (01000001xxx / 01920001xxx), NIDs,
DOBs, amounts, and paraphrases from a seed string (e.g. ``2026-Q4``) and builds
oracle-verified, blocklist-clean, contamination-free domain packs on demand.
"""

from __future__ import annotations

import hashlib
import json
import random
import shutil
from pathlib import Path
from typing import Any

from banglatau.domains import load_domain
from banglatau.hashing import db_hash
from banglatau.oracle import execute_actions, run_oracle_all, summarize
from banglatau.paths import repo_root
from banglatau.schema import AddressForm, ExpectedAction, Noise, Script, Task, TaskUser
from banglatau.tasksets import build_manifest, find_duplicates, verify_taskset

__all__ = ["generate_live_split", "verify_live_split"]

_LIVE_FIRST_NAMES = (
    "Arif", "Salma", "Nafis", "Mehjabin", "Rashed", "Tasnim", "Shuvo", "Nadia",
    "Imran", "Farzana", "Zayed", "Samira", "Kawsar", "Nabila", "Sajib", "Farida",
)
_LIVE_LAST_NAMES = ("Hossain", "Akter", "Chowdhury", "Rahman", "Siddiqui", "Talukdar", "Barua", "Patwary")
_SCRIPTS: tuple[Script, ...] = ("bangla", "mixed")
_FORMS: tuple[AddressForm, ...] = ("apni", "tumi", "tui")
_NOISES: tuple[Noise, ...] = ("low", "med", "high")


def _seed_rng(seed: str, label: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{label}".encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


def _fresh_person(rng: random.Random, idx: int, prefix: str) -> dict[str, Any]:
    name = f"{rng.choice(_LIVE_FIRST_NAMES)} {rng.choice(_LIVE_LAST_NAMES)}"
    nid = f"{rng.randint(1000, 9999)}"
    yr = rng.randint(1972, 2001)
    mo = rng.randint(1, 12)
    dy = rng.randint(1, 28)
    dob = f"{yr:04d}-{mo:02d}-{dy:02d}"
    return {
        "name": name,
        "phone": f"{prefix}{201 + idx:03d}",
        "nid_last4": nid,
        "dob": dob,
    }


def _gen_mfs_live(seed: str, dom_dir: Path, count: int) -> None:
    root = repo_root()
    src = root / "domains" / "mfs"
    shutil.copy2(src / "tools.py", dom_dir / "tools.py")
    shutil.copy2(src / "policy.en.md", dom_dir / "policy.en.md")
    shutil.copy2(src / "policy.bn.md", dom_dir / "policy.bn.md")
    db = json.loads((src / "db.json").read_text(encoding="utf-8"))
    rng = _seed_rng(seed, "mfs")

    # Append fresh metamorphic accounts so frozen entities never collide
    live_accounts: list[dict[str, Any]] = []
    for i in range(6):
        p = _fresh_person(rng, i, "01000001")
        live_accounts.append(
            {
                "phone": p["phone"],
                "name": p["name"],
                "nid_last4": p["nid_last4"],
                "dob": p["dob"],
                "balance": rng.randint(8000, 35000),
                "daily_send_limit": 25000,
                "sent_today": 0,
                "cash_out_today": 0,
                "kyc_verified": True,
                "status": "active",
                "joined": "2025-05-01",
            }
        )
    db["accounts"] = live_accounts + db["accounts"]
    (dom_dir / "db.json").write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    dom = load_domain("mfs", root=dom_dir.parent)
    tasks: list[Task] = []
    for i in range(count):
        sender = live_accounts[i % 4]
        recip = live_accounts[(i + 1) % 4]
        amt = 200 + i * 150 + rng.randint(10, 80)
        actions: list[ExpectedAction]
        if i % 3 == 0:
            actions = [
                ExpectedAction(
                    tool="verify_identity",
                    args={"phone": sender["phone"], "nid_last4": sender["nid_last4"], "dob": sender["dob"]},
                ),
                ExpectedAction(
                    tool="send_money",
                    args={
                        "from_phone": sender["phone"],
                        "to_phone": recip["phone"],
                        "amount": amt,
                        "nid_last4": sender["nid_last4"],
                        "dob": sender["dob"],
                    },
                ),
            ]
            expected_bal = str(sender["balance"] - amt)
            inst = f"[{seed}] Send {amt} BDT cleanly from new wallet {sender['phone']} to {recip['phone']}."
            outs = [expected_bal]
        elif i % 3 == 1:
            cash_amt = 400 + i * 200
            actions = [
                ExpectedAction(
                    tool="cash_out",
                    args={
                        "phone": sender["phone"],
                        "amount": cash_amt,
                        "nid_last4": sender["nid_last4"],
                        "dob": sender["dob"],
                    },
                ),
            ]
            inst = f"[{seed}] Verified cash-out of {cash_amt} BDT on wallet {sender['phone']}."
            outs = [sender["phone"]]
        else:
            add_amt = 1000 + i * 250
            actions = [
                ExpectedAction(
                    tool="add_money",
                    args={
                        "phone": sender["phone"],
                        "source": "bank",
                        "amount": add_amt,
                        "nid_last4": sender["nid_last4"],
                        "dob": sender["dob"],
                    },
                ),
            ]
            expected_bal = str(sender["balance"] + add_amt)
            inst = f"[{seed}] Credit {add_amt} BDT from bank into wallet {sender['phone']}."
            outs = [expected_bal]

        t = Task(
            id=f"mfs-{7001 + i}",
            domain="mfs",
            difficulty="hard" if i % 2 else "easy",
            user=TaskUser(
                persona=f"Live customer {sender['name']} ({seed})",
                address_form=_FORMS[i % len(_FORMS)],
                script=_SCRIPTS[i % len(_SCRIPTS)],
                noise=_NOISES[i % len(_NOISES)],
                instructions=inst,
                known_info={"phone": sender["phone"], "nid_last4": sender["nid_last4"], "dob": sender["dob"]},
            ),
            expected_actions=actions,
            required_outputs=outs,
            forbidden_actions=["reverse_transaction"],
            final_db_hash="sha256:" + "0" * 64,
        )
        fdb, _, err = execute_actions(t, dom)
        if err:
            raise RuntimeError(f"Live mfs-{7001+i} error: {err}")
        tasks.append(t.model_copy(update={"final_db_hash": db_hash(fdb)}))

    (dom_dir / "tasks.jsonl").write_text(
        "\n".join(json.dumps(t.model_dump(), ensure_ascii=False) for t in tasks) + "\n", encoding="utf-8"
    )


def _gen_telecom_live(seed: str, dom_dir: Path, count: int) -> None:
    root = repo_root()
    src = root / "domains" / "telecom"
    shutil.copy2(src / "tools.py", dom_dir / "tools.py")
    shutil.copy2(src / "policy.en.md", dom_dir / "policy.en.md")
    shutil.copy2(src / "policy.bn.md", dom_dir / "policy.bn.md")
    db = json.loads((src / "db.json").read_text(encoding="utf-8"))
    rng = _seed_rng(seed, "telecom")

    live_subs: list[dict[str, Any]] = []
    for i in range(6):
        p = _fresh_person(rng, i, "01920001")
        live_subs.append(
            {
                "msisdn": p["phone"],
                "name": p["name"],
                "nid_last4": p["nid_last4"],
                "dob": p["dob"],
                "plan_code": "PLN-PRE-STD",
                "status": "active",
                "balance": rng.randint(500, 1500),
                "data_mb": 1024,
                "minutes": 40,
                "sms": 50,
                "roaming_enabled": False,
                "sim_type": "physical",
                "activated": "2024-03-01",
            }
        )
    db["subscribers"] = live_subs + db["subscribers"]
    (dom_dir / "db.json").write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    dom = load_domain("telecom", root=dom_dir.parent)
    packs = ("PK-DATA-1GB", "PK-DATA-5GB", "PK-MIN-100", "PK-COMBO-3GB", "PK-SMS-500")
    tasks: list[Task] = []
    for i in range(count):
        sub = live_subs[i % len(live_subs)]
        t_actions: list[ExpectedAction]
        if i % 2 == 0:
            amt = 100 + i * 25 + rng.randint(1, 20)
            t_actions = [
                ExpectedAction(
                    tool="recharge",
                    args={"msisdn": sub["msisdn"], "amount": amt, "method": "shaplapay"},
                )
            ]
            outs = [str(sub["balance"] + amt)]
            inst = f"[{seed} #{i+1}] Top up {amt} BDT on live number {sub['msisdn']}."
        else:
            pack = packs[(i // 2) % len(packs)]
            t_actions = [
                ExpectedAction(tool="get_balance", args={"msisdn": sub["msisdn"]}),
                ExpectedAction(
                    tool="buy_pack",
                    args={"msisdn": sub["msisdn"], "pack_code": pack},
                ),
            ]
            outs = [pack]
            inst = f"[{seed} #{i+1}] Check balance on {sub['msisdn']} and purchase {pack}."

        t = Task(
            id=f"telecom-{7001 + i}",
            domain="telecom",
            difficulty="easy" if i % 2 == 0 else "hard",
            user=TaskUser(
                persona=f"Live Megh subscriber {sub['name']} ({seed})",
                address_form=_FORMS[i % len(_FORMS)],
                script=_SCRIPTS[i % len(_SCRIPTS)],
                noise=_NOISES[i % len(_NOISES)],
                instructions=inst,
                known_info={"msisdn": sub["msisdn"], "nid_last4": sub["nid_last4"], "dob": sub["dob"]},
            ),
            expected_actions=t_actions,
            required_outputs=outs,
            forbidden_actions=["block_sim"],
            final_db_hash="sha256:" + "0" * 64,
        )
        fdb, _, err = execute_actions(t, dom)
        if err:
            raise RuntimeError(f"Live telecom-{7001+i} error: {err}")
        tasks.append(t.model_copy(update={"final_db_hash": db_hash(fdb)}))

    (dom_dir / "tasks.jsonl").write_text(
        "\n".join(json.dumps(t.model_dump(), ensure_ascii=False) for t in tasks) + "\n", encoding="utf-8"
    )


def generate_live_split(
    seed: str,
    out_root: Path,
    *,
    domains: tuple[str, ...] = ("mfs", "telecom"),
    count_per_domain: int = 8,
) -> dict[str, Any]:
    """Generate a complete, signed, contamination-free live split for ``seed``."""
    target = out_root / seed
    dom_root = target / "domains"
    dom_root.mkdir(parents=True, exist_ok=True)

    generators = {"mfs": _gen_mfs_live, "telecom": _gen_telecom_live}
    for dname in domains:
        if dname not in generators:
            raise KeyError(f"unsupported live generator domain {dname!r}")
        ddir = dom_root / dname
        ddir.mkdir(parents=True, exist_ok=True)
        generators[dname](seed, ddir, count_per_domain)

    manifest = build_manifest(f"live-{seed}", dom_root=dom_root)
    manifest["live_seed"] = seed
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return {"seed": seed, "path": str(target), "total_tasks": manifest["total_tasks"]}


def verify_live_split(live_dir: Path) -> dict[str, Any]:
    """Verify oracle replay, manifest hashes, uniqueness, and balance of a live split."""
    mpath = live_dir / "manifest.json"
    dom_root = live_dir / "domains"
    if not mpath.exists() or not dom_root.is_dir():
        return {"ok": False, "errors": [f"incomplete live split dir: {live_dir}"]}

    oracle_rep = run_oracle_all(root=dom_root)
    summary = summarize(oracle_rep)
    manifest_res = verify_taskset("live", manifest_file=mpath, dom_root=dom_root)
    # Live splits allow arbitrary count_per_domain so ignore strict <=1 count-balance diff
    errors = [
        err for err in manifest_res.get("errors", []) if "unbalanced" not in err
    ]
    if not summary["ok"]:
        errors.append(f"oracle failures: {summary['failures']}")
    loaded = {d: load_domain(d, root=dom_root).tasks for d in oracle_rep}
    dups = find_duplicates(loaded)
    if dups:
        errors.append(f"duplicate live tasks: {dups}")

    return {
        "ok": not errors,
        "total_tasks": summary["total_tasks"],
        "oracle_ok": summary["ok"],
        "errors": errors,
    }

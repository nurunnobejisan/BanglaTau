#!/usr/bin/env python3
"""Pre-flight reproducibility gate for the BanglaTau v5.0.0 matrix.

The gate deliberately *fails closed*. It never invents review status, never
treats a proposed config as verified, and never rewrites a taskset. Two modes:

``--generate-manifest``
    Write ``tests/data/cmi_gold.manifest.json`` from the actual JSONL. The
    ``unreviewed_count`` it records is the true count of ``"reviewed": false``
    rows, so generating the manifest does **not** pass the gate while human
    labelling is outstanding.

``--pin``
    Write ``results/pinned/baseline_v5.json`` pinning the active taskset
    fingerprint and scorer hashes. The file is written with
    ``"status": "proposed"``; only a human may flip it to ``"verified"``.

Default mode checks every gate item and exits non-zero if any fails.

Usage::

    uv run python scripts/preflight_gate.py --generate-manifest
    uv run python scripts/preflight_gate.py --pin
    uv run python scripts/preflight_gate.py --json-out results/audits/preflight_gate.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.audit_common import (  # noqa: E402
    REPO_ROOT,
    discover_result_files,
    load_json,
    load_jsonl,
    load_taskset_manifest,
    relpath,
    sha256_file,
    sha256_file_hex,
    write_json,
)

CMI_GOLD_PATH = REPO_ROOT / "tests" / "data" / "cmi_gold.jsonl"
CMI_MANIFEST_PATH = REPO_ROOT / "tests" / "data" / "cmi_gold.manifest.json"
PINNED_CONFIG_PATH = REPO_ROOT / "results" / "pinned" / "baseline_v5.json"
ACTIVE_TASKSET = "v5.0"
EXPECTED_BRANCH = "feat/v5-full-baseline-and-freeze"
SCORER_FILES = {
    "judges_sha256": REPO_ROOT / "banglatau" / "judges" / "judges.py",
    "scoring_sha256": REPO_ROOT / "banglatau" / "scoring.py",
}
MATRIX = {
    "domains": ["mfs", "fcommerce", "bank", "telecom"],
    "conditions": ["C0", "C1", "C2", "C3"],
    "trials": 4,
    "seed": 0,
    "max_steps": 30,
}
DEFAULT_MODELS = ["qwen3.5:9b", "qwen2.5:7b", "gemma2:9b", "llama3.1:8b", "mistral:7b"]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# --------------------------------------------------------------------------- #
# CMI gold manifest
# --------------------------------------------------------------------------- #
def compute_cmi_manifest(path: Path = CMI_GOLD_PATH) -> dict[str, Any]:
    """Return a manifest describing the CMI gold set as it exists on disk."""
    rows = load_jsonl(path)
    reviewed = sum(1 for row in rows if row.get("reviewed") is True)
    by_category: dict[str, int] = {}
    for row in rows:
        category = str(row.get("category") or "unknown")
        by_category[category] = by_category.get(category, 0) + 1
    return {
        "schema": "banglatau-cmi-gold-manifest/v1",
        "path": relpath(path),
        "sha256": sha256_file_hex(path),
        "records": len(rows),
        "reviewed_count": reviewed,
        "unreviewed_count": len(rows) - reviewed,
        "by_category": dict(sorted(by_category.items())),
        "generated_at": _now(),
        "review_note": (
            "unreviewed_count is derived from each row's 'reviewed' flag. "
            "Only human review may set it to true."
        ),
    }


def check_cmi_manifest(path: Path = CMI_MANIFEST_PATH) -> dict[str, Any]:
    """Check that the CMI manifest exists and matches the JSONL with 0 unreviewed."""
    reasons: list[str] = []
    if not path.is_file():
        return {
            "passed": False,
            "reasons": [
                f"{relpath(path)} does not exist; run --generate-manifest",
            ],
        }
    manifest = load_json(path)
    if not isinstance(manifest, dict):
        return {"passed": False, "reasons": ["CMI manifest is not a JSON object"]}
    actual = compute_cmi_manifest()
    if manifest.get("sha256") != actual["sha256"]:
        reasons.append(
            f"sha256 mismatch: manifest={manifest.get('sha256')} actual={actual['sha256']}"
        )
    if int(manifest.get("records", -1)) != actual["records"]:
        reasons.append(
            f"records mismatch: manifest={manifest.get('records')} actual={actual['records']}"
        )
    if manifest.get("unreviewed_count") != actual["unreviewed_count"]:
        reasons.append(
            "unreviewed_count mismatch: "
            f"manifest={manifest.get('unreviewed_count')} actual={actual['unreviewed_count']}"
        )
    if actual["unreviewed_count"] != 0:
        reasons.append(
            f"{actual['unreviewed_count']} of {actual['records']} CMI gold rows are "
            "unreviewed; human CMI sign-off (issue #30) is required"
        )
    return {
        "passed": not reasons,
        "reasons": reasons,
        "manifest": manifest,
        "actual": actual,
    }


# --------------------------------------------------------------------------- #
# Scorer / taskset identity
# --------------------------------------------------------------------------- #
def current_identity() -> dict[str, Any]:
    """Return the active taskset fingerprint and scorer file hashes."""
    manifest = load_taskset_manifest(ACTIVE_TASKSET)
    identity: dict[str, Any] = {
        "taskset_version": manifest.get("version"),
        "taskset_fingerprint_sha256": manifest.get("condition_fingerprint_sha256"),
        "manifest_sha256": sha256_file(_ROOT / "banglatau" / "tasksets" / ACTIVE_TASKSET / "manifest.json"),
        "package_version": manifest.get("package_version"),
    }
    for key, path in SCORER_FILES.items():
        identity[key] = sha256_file_hex(path) if path.is_file() else None
    return identity


def check_pinned_config(path: Path = PINNED_CONFIG_PATH) -> dict[str, Any]:
    """Check the pinned baseline config exists and matches taskset + scorer."""
    reasons: list[str] = []
    if not path.is_file():
        return {
            "passed": False,
            "reasons": [f"{relpath(path)} does not exist; run --pin to propose one"],
        }
    pinned = load_json(path)
    if not isinstance(pinned, dict):
        return {"passed": False, "reasons": ["pinned config is not a JSON object"]}
    identity = current_identity()
    if pinned.get("status") != "verified":
        reasons.append(
            f"pinned config status is {pinned.get('status')!r}; only 'verified' passes the gate"
        )
    if pinned.get("taskset_version") != identity["taskset_version"]:
        reasons.append(
            f"taskset_version mismatch: pinned={pinned.get('taskset_version')} "
            f"active={identity['taskset_version']}"
        )
    if pinned.get("taskset_fingerprint_sha256") != identity["taskset_fingerprint_sha256"]:
        reasons.append("taskset fingerprint mismatch between pinned config and active manifest")
    scorer = pinned.get("scorer") if isinstance(pinned.get("scorer"), dict) else {}
    for key in SCORER_FILES:
        if scorer.get(key) != identity[key]:
            reasons.append(f"scorer {key} mismatch: pinned={scorer.get(key)} active={identity[key]}")
    return {"passed": not reasons, "reasons": reasons, "pinned": pinned, "active": identity}


# --------------------------------------------------------------------------- #
# Pilot config extraction
# --------------------------------------------------------------------------- #
def extract_pilot_config(paths: list[Path]) -> dict[str, Any]:
    """Summarise the config actually recorded in pilot result files."""
    if not paths:
        return {"status": "missing", "results": 0}
    versions: dict[str, int] = {}
    models: dict[str, int] = {}
    cells: list[dict[str, Any]] = []
    for path in paths:
        data = load_json(path)
        if not isinstance(data, dict):
            continue
        version = str(data.get("taskset_version") or "unknown")
        versions[version] = versions.get(version, 0) + 1
        model = str(data.get("agent_model") or "unknown")
        models[model] = models.get(model, 0) + 1
        cells.append(
            {
                "file": relpath(path),
                "taskset_version": version,
                "domain": data.get("domain"),
                "condition_id": data.get("condition_id"),
                "trials": data.get("trials"),
                "seed": data.get("seed"),
                "agent_temperature": data.get("agent_temperature"),
                "user_temperature": data.get("user_temperature"),
                "max_steps": data.get("max_steps"),
                "agent_model": data.get("agent_model"),
                "user_model": data.get("user_model"),
                "prompt_hashes": data.get("prompt_hashes"),
            }
        )
    return {
        "status": "found",
        "results": len(paths),
        "taskset_versions": versions,
        "models": models,
        "cells": cells,
        "trials": sorted({c["trials"] for c in cells if c.get("trials") is not None}),
        "seeds": sorted({c["seed"] for c in cells if c.get("seed") is not None}),
    }


def check_pilot_config(paths: list[Path]) -> dict[str, Any]:
    """Check the pilot config exists and matches the active taskset identity."""
    pilot = extract_pilot_config(paths)
    if pilot.get("status") == "missing":
        return {"passed": False, "reasons": ["no pilot result files found"], "pilot": pilot}
    reasons: list[str] = []
    versions = pilot.get("taskset_versions") or {}
    if ACTIVE_TASKSET not in versions:
        reasons.append(
            f"pilot was run on taskset {sorted(versions)} but the active taskset is {ACTIVE_TASKSET}"
        )
    return {"passed": not reasons, "reasons": reasons, "pilot": pilot}


# --------------------------------------------------------------------------- #
# Git state
# --------------------------------------------------------------------------- #
def git_state() -> dict[str, Any]:
    """Return the current branch, commit and dirty flag (best effort)."""

    def _git(*args: str) -> str:
        try:
            completed = subprocess.run(
                ["git", *args],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            return completed.stdout.strip()
        except OSError:
            return ""

    return {
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "commit": _git("rev-parse", "HEAD"),
        "dirty": bool(_git("status", "--porcelain")),
    }


def check_branch(state: dict[str, Any]) -> dict[str, Any]:
    """Check the working branch is the dedicated freeze branch."""
    branch = state.get("branch") or "unknown"
    return {
        "passed": branch == EXPECTED_BRANCH,
        "reasons": [] if branch == EXPECTED_BRANCH else [f"branch is {branch!r}, expected {EXPECTED_BRANCH!r}"],
        "branch": branch,
    }


# --------------------------------------------------------------------------- #
# Modes
# --------------------------------------------------------------------------- #
def build_pinned_config(models: list[str]) -> dict[str, Any]:
    """Return a *proposed* pinned baseline config (status is never 'verified')."""
    identity = current_identity()
    return {
        "schema": "banglatau-pinned-baseline/v1",
        "status": "proposed",
        "created_at": _now(),
        "package_version": identity["package_version"],
        "taskset_version": identity["taskset_version"],
        "taskset_fingerprint_sha256": identity["taskset_fingerprint_sha256"],
        "manifest_sha256": identity["manifest_sha256"],
        "scorer": {
            "version": identity["package_version"],
            "judges_sha256": identity["judges_sha256"],
            "scoring_sha256": identity["scoring_sha256"],
        },
        "matrix": MATRIX,
        "models": [{"name": name} for name in models],
        "note": (
            "status='proposed' means no human has verified this pin. Flip to "
            "'verified' only after the CMI review gate (issue #30) is signed off."
        ),
    }


def run_gate(pilot_results: Path | None = None) -> dict[str, Any]:
    """Run every gate check and return a machine-readable report."""
    state = git_state()
    pilot_paths: list[Path] = []
    if pilot_results is not None and pilot_results.exists():
        pilot_paths = discover_result_files([pilot_results])
    checks = {
        "cmi_gold_manifest": check_cmi_manifest(),
        "pinned_baseline_config": check_pinned_config(),
        "pilot_config": check_pilot_config(pilot_paths),
        "branch": check_branch(state),
    }
    blocking = [
        f"{name}: {reason}"
        for name, result in checks.items()
        for reason in result.get("reasons", [])
    ]
    return {
        "schema": "banglatau-preflight-gate/v1",
        "generated_at": _now(),
        "repo": state,
        "active": current_identity(),
        "checks": checks,
        "gate_passed": not blocking,
        "blocking": blocking,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--generate-manifest",
        action="store_true",
        help="write tests/data/cmi_gold.manifest.json from the JSONL",
    )
    parser.add_argument(
        "--pin",
        action="store_true",
        help="write a proposed results/pinned/baseline_v5.json",
    )
    parser.add_argument(
        "--models",
        default=",".join(DEFAULT_MODELS),
        help="comma-separated model names recorded in the pinned config",
    )
    parser.add_argument(
        "--pilot-results",
        type=Path,
        default=REPO_ROOT / "results" / "ablation-normalized",
        help="directory holding pilot result JSONs (default: results/ablation-normalized)",
    )
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.generate_manifest:
        manifest = compute_cmi_manifest()
        write_json(CMI_MANIFEST_PATH, manifest)
        print(
            f"wrote {CMI_MANIFEST_PATH.relative_to(REPO_ROOT)}: "
            f"{manifest['records']} records, {manifest['unreviewed_count']} unreviewed"
        )
        if manifest["unreviewed_count"]:
            print("gate will remain BLOCKED until human review marks every row reviewed")

    if args.pin:
        models = [name.strip() for name in args.models.split(",") if name.strip()]
        write_json(PINNED_CONFIG_PATH, build_pinned_config(models))
        print(f"wrote proposed pin {PINNED_CONFIG_PATH.relative_to(REPO_ROOT)} (status=proposed)")

    if args.generate_manifest or args.pin:
        return 0

    report = run_gate(args.pilot_results)
    if args.json_out:
        write_json(args.json_out, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

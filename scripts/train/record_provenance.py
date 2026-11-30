"""Write training provenance to a sidecar file, never into result JSON.

The v2 result schema is left byte-identical.  This helper keys provenance by
the `run_id` already present in each result file.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from banglatau.compare import _load_result_files  # noqa: E402

MIN_COMPLIANCE = 0.90


def _load_sidecar(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema": "banglatau-train-provenance/v1", "runs": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("runs"), dict):
        data["runs"] = {}
    return data


def record(
    run_dirs: list[Path],
    *,
    out: Path,
    stage: str,
    trained_on: str,
    decontaminated: bool,
    dry_run: bool,
) -> dict[str, Any]:
    sidecar = _load_sidecar(out)
    for run_dir in run_dirs:
        for result in _load_result_files([run_dir]):
            run_id = str(result.get("run_id") or "unknown")
            compliance = float(result.get("simulator_compliance", 1.0) or 0.0)
            sidecar["runs"][run_id] = {
                "stage": stage,
                "trained_on": trained_on,
                "decontaminated": decontaminated,
                "simulator_compliance": compliance,
                "compliance_ok": compliance >= MIN_COMPLIANCE
                and not result.get("simulator_noncompliant"),
                "notes": "dry_run; no model evaluation" if dry_run else "local vLLM evaluation",
            }
    if not any(run_dir.exists() for run_dir in run_dirs):
        sidecar["not_measured"] = (
            "no result files found; evaluation was not run in this environment"
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(sidecar, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return sidecar


def check_compliance(run_dirs: list[Path]) -> tuple[bool, list[str]]:
    problems: list[str] = []
    for run_dir in run_dirs:
        for result in _load_result_files([run_dir]):
            compliance = float(result.get("simulator_compliance", 1.0) or 0.0)
            if compliance < MIN_COMPLIANCE or result.get("simulator_noncompliant"):
                problems.append(
                    f"{result.get('domain', '?')}/{result.get('condition_id', '?')}: "
                    f"compliance {compliance} < {MIN_COMPLIANCE}"
                )
    return (not problems), problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", action="append", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "train" / "PROVENANCE.json")
    parser.add_argument("--stage", default="baseline")
    parser.add_argument("--trained-on", default="none")
    parser.add_argument("--decontaminated", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)

    if args.check_only:
        ok, problems = check_compliance(args.run_dir)
        print(json.dumps({"compliance_ok": ok, "problems": problems}, ensure_ascii=False))
        return 0 if ok else 1
    sidecar = record(
        args.run_dir,
        out=args.out,
        stage=args.stage,
        trained_on=args.trained_on,
        decontaminated=args.decontaminated,
        dry_run=args.dry_run,
    )
    ok, problems = check_compliance(args.run_dir)
    print(
        json.dumps(
            {"runs": len(sidecar["runs"]), "compliance_ok": ok, "problems": problems},
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

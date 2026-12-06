"""Generate and freeze banglatau/tasksets/{v3.0,v3.0-safe}/manifest.json."""

from __future__ import annotations

import json
from pathlib import Path

from banglatau.tasksets import build_manifest, verify_taskset

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    targets = [
        ("v3.0", ROOT / "eval" / "v3.0" / "domains"),
        ("v3.0-safe", ROOT / "eval" / "v3.0-safe" / "domains"),
    ]
    for version, dom_root in targets:
        manifest = build_manifest(version=version, dom_root=dom_root)
        manifest["conditions"] = ["C0", "C1", "C2", "C3", "C4", "C5", "C6"]
        out = ROOT / "banglatau" / "tasksets" / version / "manifest.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        res = verify_taskset(version)
        if not res["ok"]:
            raise RuntimeError(f"Taskset {version} verification failed: {res['errors']}")
        print(f"Froze {version} manifest ({res['total_tasks']} tasks) -> {out}")


if __name__ == "__main__":
    main()

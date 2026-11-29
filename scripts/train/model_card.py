"""Model-card writer shared by the SFT/DPO/GRPO stages."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


def file_sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def git_sha(root: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "not available"


def write_model_card(
    out_dir: Path,
    *,
    stage: str,
    base_model: str,
    data: dict[str, Any],
    hyperparams: dict[str, Any],
    seed: int,
    root: Path,
) -> Path:
    """Write a deterministic model card with provenance for one training stage."""
    out_dir.mkdir(parents=True, exist_ok=True)
    card = {
        "stage": stage,
        "base_model": base_model,
        "data": data,
        "hyperparams": hyperparams,
        "seed": seed,
        "git_sha": git_sha(root),
    }
    path = out_dir / "model_card.json"
    path.write_text(json.dumps(card, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return path

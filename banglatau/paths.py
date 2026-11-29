"""Filesystem locations used by BanglaTau.

The benchmark data (domains/, results/) lives at the repository top level, not
inside the Python package, so that the layout reads like a research repo.  In an
editable install (and in a wheel install, where ``domains`` is force-included)
the package's parent directory is the repository root, so the defaults below
work.  ``BANGLATAU_DOMAINS`` overrides the domains directory for exotic
setups (e.g. a dataset checked out elsewhere).
"""

from __future__ import annotations

import os
from pathlib import Path

__all__ = ["configs_dir", "domains_dir", "repo_root", "results_dir"]


def repo_root() -> Path:
    """Return the repository root (the directory containing ``pyproject.toml``)."""
    return Path(__file__).resolve().parent.parent


def configs_dir() -> Path:
    """Return the directory holding benchmark configuration files."""
    env = os.environ.get("BANGLATAU_CONFIGS")
    if env:
        return Path(env).expanduser().resolve()
    return repo_root() / "configs"


def domains_dir() -> Path:
    """Return the directory holding the four benchmark domains."""
    env = os.environ.get("BANGLATAU_DOMAINS")
    if env:
        return Path(env).expanduser().resolve()
    return repo_root() / "domains"


def results_dir() -> Path:
    """Return the default results directory."""
    env = os.environ.get("BANGLATAU_RESULTS")
    if env:
        return Path(env).expanduser().resolve()
    return repo_root() / "results"

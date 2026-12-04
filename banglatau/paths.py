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

__all__ = ["domains_dir", "repo_root", "results_dir", "tasks_dir"]


def repo_root() -> Path:
    """Return the repository root (the directory containing ``pyproject.toml``)."""
    return Path(__file__).resolve().parent.parent


def domains_dir() -> Path:
    """Return the directory holding the four benchmark domains.

    Resolution order: ``BANGLATAU_DOMAINS`` env -> ``banglatau/domains`` (wheel)
    -> ``<repo_root>/domains`` (editable install).
    """
    env = os.environ.get("BANGLATAU_DOMAINS")
    if env:
        return Path(env).expanduser().resolve()
    pkg_domains = Path(__file__).resolve().parent / "domains"
    if (pkg_domains / "mfs" / "db.json").is_file():
        return pkg_domains
    return repo_root() / "domains"


def tasks_dir() -> Path:
    """Return the top-level ``tasks/`` directory (used for cross-domain tasks)."""
    env = os.environ.get("BANGLATAU_TASKS")
    if env:
        return Path(env).expanduser().resolve()
    pkg_tasks = Path(__file__).resolve().parent / "tasks"
    if (pkg_tasks / "cross_domain" / "tasks.jsonl").is_file():
        return pkg_tasks
    return repo_root() / "tasks"


def results_dir() -> Path:
    """Return the default results directory."""
    env = os.environ.get("BANGLATAU_RESULTS")
    if env:
        return Path(env).expanduser().resolve()
    return repo_root() / "results"

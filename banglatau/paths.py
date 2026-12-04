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

__all__ = ["domains_dir", "repo_root", "results_dir"]


def repo_root() -> Path:
    """Return the repository root (the directory containing ``pyproject.toml``)."""
    return Path(__file__).resolve().parent.parent


def _has_domain_data(path: Path) -> bool:
    return path.is_dir() and any((p / "db.json").exists() for p in path.iterdir() if p.is_dir())


def domains_dir() -> Path:
    """Return the directory holding the four benchmark domains.

    Resolution order: ``BANGLATAU_DOMAINS`` env -> ``banglatau/domains`` (wheel,
    when it actually contains domain data) -> ``<repo_root>/domains`` (editable
    install / repo checkout).
    """
    env = os.environ.get("BANGLATAU_DOMAINS")
    if env:
        return Path(env).expanduser().resolve()
    pkg_domains = Path(__file__).resolve().parent / "domains"
    if _has_domain_data(pkg_domains):
        return pkg_domains
    repo = repo_root() / "domains"
    if _has_domain_data(repo):
        return repo
    # Fall back to the historical locations even if empty, for clear errors.
    return pkg_domains if pkg_domains.is_dir() else repo


def results_dir() -> Path:
    """Return the default results directory."""
    env = os.environ.get("BANGLATAU_RESULTS")
    if env:
        return Path(env).expanduser().resolve()
    return repo_root() / "results"

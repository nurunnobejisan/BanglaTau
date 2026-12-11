"""Host-execution policy for shell, OS, and meta-agent conditions.

Model-controlled shell commands must never run directly on the host by
default.  Conditions ``C11`` (terminal), ``C15`` (OS/CLI), and ``C18``
(meta-agent pytest/mypy) are safe in one of two modes:

``container``
    The whole benchmark runs inside a container started with
    ``--network none`` (the offline compose profile does this). Container
    execution is *detected* from runtime markers (``/.dockerenv``,
    ``/run/.containerenv``, cgroup), never trusted from an env var alone:
    ``BANGLATAU_SANDBOX_MODE=container`` on a bare host is a self-asserted
    claim, recorded as a host opt-in and rejected by the leaderboard.

``docker``
    Each terminal episode launches a disposable Docker container with
    ``--network=none`` and resource limits.

For local development only, an explicit opt-in is available:

``BANGLATAU_ALLOW_HOST_EXECUTION=1``

The opt-in is recorded in every result file as ``host_execution_opt_in``; the
leaderboard rejects such results.  It must never be set for a published
evaluation run.
"""

from __future__ import annotations

import os
from pathlib import Path

__all__ = [
    "HostExecutionDisabled",
    "host_execution_allowed",
    "in_container",
    "require_host_execution",
    "sandbox_mode",
]

HOST_EXECUTION_ENV = "BANGLATAU_ALLOW_HOST_EXECUTION"
SANDBOX_MODE_ENV = "BANGLATAU_SANDBOX_MODE"

_TRUTHY = {"1", "true", "yes", "on"}


class HostExecutionDisabled(RuntimeError):
    """Raised when model-controlled execution would escape the sandbox."""


_CONTAINER_MARKERS = (Path("/.dockerenv"), Path("/run/.containerenv"))
_CGROUP_PATH = Path("/proc/1/cgroup")
_CONTAINER_TOKENS = ("docker", "kubepods", "containerd", "libpod")


def _detect_container() -> bool:
    """Detect actual container execution from runtime markers/cgroup, not env."""
    if any(path.exists() for path in _CONTAINER_MARKERS):
        return True
    try:
        cgroup = _CGROUP_PATH.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return any(token in cgroup for token in _CONTAINER_TOKENS)


def _env_container_claimed() -> bool:
    return os.environ.get(SANDBOX_MODE_ENV, "").strip().lower() == "container"


def sandbox_mode() -> str:
    """Return the effective sandbox mode.

    ``container`` means container execution was detected; a bare
    ``BANGLATAU_SANDBOX_MODE=container`` on a host is reported honestly as
    ``self_asserted_container``.
    """
    if in_container():
        return "container"
    if _env_container_claimed():
        return "self_asserted_container"
    mode = os.environ.get(SANDBOX_MODE_ENV, "").strip().lower()
    return mode or ("host" if host_execution_allowed() else "unset")


def in_container() -> bool:
    """Whether the process is actually running inside a container."""
    return _detect_container()


def host_execution_allowed() -> bool:
    """Return ``True`` only for a detected container or an explicit opt-in.

    An env-only ``BANGLATAU_SANDBOX_MODE=container`` claim on a bare host is
    treated as an explicit opt-in (same trust level as
    ``BANGLATAU_ALLOW_HOST_EXECUTION=1``) and is recorded as such.
    """
    if in_container() or _env_container_claimed():
        return True
    return os.environ.get(HOST_EXECUTION_ENV, "").strip().lower() in _TRUTHY


def require_host_execution(context: str) -> None:
    """Fail closed unless shell execution is explicitly sandboxed or opted in."""
    if host_execution_allowed():
        return
    raise HostExecutionDisabled(
        f"{context} needs a shell sandbox. Run inside the project container "
        f"(docker compose --profile offline run --rm offline ...) or a "
        f"disposable Docker sandbox. For local development only, set "
        f"{HOST_EXECUTION_ENV}=1. Refusing to execute model-controlled "
        f"commands on the host."
    )


def repo_relative(path: str | Path) -> str:
    """Best-effort repository-relative display path for diagnostics."""
    try:
        return str(Path(path).resolve().relative_to(Path.cwd().resolve()))
    except (OSError, ValueError):
        return str(path)

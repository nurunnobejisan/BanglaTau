"""Project-wide launch defaults and scope constants.

This module is the single source of truth for values that must stay aligned
across the CLI, runner, scripts, manifests, and documentation.

Launch scope is intentionally narrower than the full research suite:

* conditions ``C0``--``C3`` only;
* the frozen four-domain ``v1.0`` core (``mfs``, ``fcommerce``, ``bank``,
  ``telecom``) with 192 tasks;
* every other condition and manifest is preview / experimental until a real
  multi-model evaluation and human validation have been completed.
"""

from __future__ import annotations

__all__ = [
    "CANARY_TOKEN",
    "DEFAULT_BUDGET_USD",
    "DEFAULT_MAX_STEPS",
    "DEFAULT_USER_MODEL",
    "DEFAULT_USER_MODEL_NOTE",
    "EXPERIMENTAL_CONDITIONS",
    "LAUNCH_CONDITIONS",
    "LAUNCH_CORE_TASKS",
    "LAUNCH_DOMAINS",
]

#: Conditions that are in scope for a credible launch.  ``C4``--``C24`` remain
#: available for research but must be labelled experimental until validated.
LAUNCH_CONDITIONS: tuple[str, ...] = ("C0", "C1", "C2", "C3")

#: Conditions outside launch scope. They remain available for research but must
#: be labelled experimental in release material.
EXPERIMENTAL_CONDITIONS: tuple[str, ...] = tuple(f"C{i}" for i in range(4, 25))

#: Domains in the immutable ``v1.0`` core.
LAUNCH_DOMAINS: tuple[str, ...] = ("mfs", "fcommerce", "bank", "telecom")

#: Number of tasks in the frozen ``v1.0`` core.
LAUNCH_CORE_TASKS = 192

#: Default per-run spend cap.  A credible ``C0``--``C3`` matrix on the 192-task
#: core is 3,072 episodes per model, so a $5 cap only produces misleading
#: partial runs.  Callers can lower this explicitly for smoke tests.
DEFAULT_BUDGET_USD = 50.0

#: Pinned reference user-simulator model for real (non-mock) runs.  Must be a
#: valid LiteLLM model id.  The value is recorded in every result JSON as
#: ``user_model`` together with ``user_model_source`` so runs are reproducible.
DEFAULT_USER_MODEL = "openai/gpt-4.1-mini"
DEFAULT_USER_MODEL_NOTE = (
    "Pinned reference simulator. Change only with a documented ablation; "
    "every result records the resolved model and its source."
)

DEFAULT_MAX_STEPS = 30

#: Public canary embedded in the ``v1.1`` release tooling.  It is intentionally
#: not a secret: its purpose is to make verbatim benchmark leakage detectable in
#: model outputs and training corpora.
CANARY_TOKEN = "BANGLATAU_CANARY_9F2C7E14A6B84D0E"

"""BanglaTau: a Tool-Agent-User benchmark for Bangla and Banglish customer-service agents.

BanglaTau is a fully localized, executable benchmark in the style of tau-bench:
an LLM user simulator speaks messy Bangla / Banglish / code-mixed Bangla-English,
an agent must follow a policy document and call deterministic domain tools, and
the episode is scored on the final database state plus what the agent said.

Everything in this repository (brands, people, accounts, transactions) is
synthetic and fictional. See README.md and LICENSE-DATA.
"""

__version__ = "5.0.0"

from banglatau.schema import ExpectedAction, Task, TaskUser, load_tasks, validate_tasks

__all__ = [
    "ExpectedAction",
    "Task",
    "TaskUser",
    "__version__",
    "load_tasks",
    "validate_tasks",
]

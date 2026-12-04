"""C11 multi-session domain tools.

The implementation lives in :mod:`banglatau.core.session` so enterprise forks
can reuse the SLA/memory engine with their own ``db.json``.  This module is the
thin domain registration layer that ``load_domain("multi_session")`` loads.
"""

from __future__ import annotations

from banglatau.core.session import READ, TOOLS, WRITE

__all__ = ["READ", "TOOLS", "WRITE"]

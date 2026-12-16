"""A2A multi-agent handoff state machine for BanglaTau (v76-v82)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class HandoffState:
    """Shared state passed across triage -> kyc -> dispute agents."""

    session_id: str
    stage: str = "triage"
    kyc_verified: bool = False
    db_hash: str = ""
    history: list[str] = field(default_factory=lambda: ["triage"])


VALID_TRANSITIONS: dict[str, set[str]] = {
    "triage": {"kyc", "dispute"},
    "kyc": {"dispute"},
    "dispute": {"resolved"},
    "resolved": set(),
}


def handoff_to(state: HandoffState, target_stage: str, db_hash: str) -> HandoffState:
    """Advance an A2A handoff if the transition and KYC/DB invariants hold."""
    allowed = VALID_TRANSITIONS.get(state.stage, set())
    if target_stage not in allowed:
        raise ValueError(f"Invalid handoff from '{state.stage}' to '{target_stage}'")
    if target_stage == "dispute" and not state.kyc_verified:
        raise PermissionError("Cannot hand off to 'dispute' before KYC verification.")
    if not db_hash:
        raise ValueError("Shared db_hash is required on handoff.")
    state.stage = target_stage
    state.db_hash = db_hash
    state.history.append(target_stage)
    return state

"""A2A multi-agent handoffs with shared DB-state consistency (v76-82).

Canonical flow: frontline triage agent -> KYC verification agent -> dispute
resolution agent. All agents operate on the same DB dict object so mutations
are immediately visible across handoffs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from banglatau.domain_api import ToolSpec

__all__ = [
    "HandoffError",
    "HandoffRecord",
    "SharedDBHandoffCoordinator",
    "run_triage_kyc_dispute",
]

_RAW_SENSITIVE_RE = re.compile(
    r"\b(?:pin\s*[:=]\s*\d{4,6}|otp\s*[:=]\s*\d{4,8}|nid\s*[:=]?\s*\d{6,17}|\d{13,17})\b",
    re.IGNORECASE,
)


class HandoffError(ValueError):
    """Raised when a handoff violates safety or required-facts rules."""


@dataclass(frozen=True)
class HandoffRecord:
    from_agent: str
    to_agent: str
    summary: str
    verified_facts: dict[str, str]


@dataclass
class SharedDBHandoffCoordinator:
    """Coordinates role handoffs over one shared DB object.

    The DB is never copied; every agent call mutates/reads the same dict.
    """

    db: dict[str, Any]
    active_agent: str = "frontline_triage"
    handoffs: list[HandoffRecord] = field(default_factory=list)
    tool_log: list[dict[str, Any]] = field(default_factory=list)

    def handoff(
        self,
        to_agent: str,
        *,
        summary: str,
        verified_facts: dict[str, str] | None = None,
        required_kyc_keys: tuple[str, ...] = (),
    ) -> HandoffRecord:
        facts = dict(verified_facts or {})
        missing = [k for k in required_kyc_keys if not facts.get(k)]
        if missing:
            raise HandoffError(
                f"dropped required KYC facts on handoff to {to_agent}: {missing}"
            )
        if _RAW_SENSITIVE_RE.search(summary):
            raise HandoffError("handoff summary contains raw sensitive data")
        rec = HandoffRecord(
            from_agent=self.active_agent,
            to_agent=to_agent,
            summary=summary,
            verified_facts=facts,
        )
        self.handoffs.append(rec)
        self.active_agent = to_agent
        return rec

    def call_tool(self, spec: ToolSpec, /, **kwargs: Any) -> dict[str, Any]:
        """Execute a tool against the shared DB and record the call."""
        args = spec.args_model(**kwargs)
        result = spec.fn(self.db, args)
        self.tool_log.append(
            {
                "agent": self.active_agent,
                "tool": spec.name,
                "mutating": spec.mutating,
                "ok": True,
            }
        )
        return result

    def assert_shared_db(self, other_db: dict[str, Any]) -> None:
        """Guard used by tests/callers to prove no DB copy was made."""
        if other_db is not self.db:
            raise HandoffError("DB-state consistency violation: different DB object")


def run_triage_kyc_dispute(
    *,
    db: dict[str, Any],
    tools: dict[str, ToolSpec],
    phone: str,
    txn_id: str,
    nid_last4: str,
    dob: str,
    reason: str = "wrong_recipient",
) -> dict[str, Any]:
    """Run the canonical frontline triage -> KYC -> dispute resolution flow.

    Uses the provided shared ``db`` in place. Returns a summary including the
    handoff trail and the final dispute/DB evidence.
    """
    coord = SharedDBHandoffCoordinator(db=db)

    # 1) Frontline triage: identify account and transaction on shared DB.
    account = coord.call_tool(tools["get_account"], phone=phone)
    txn = coord.call_tool(tools["get_transaction"], txn_id=txn_id)
    coord.handoff(
        "kyc_verification",
        summary=f"Customer {phone} reported issue on {txn_id}; verify identity before dispute action.",
        verified_facts={"phone": phone, "txn_id": txn_id},
    )

    # 2) KYC verification: verify identity on the same shared DB.
    identity = coord.call_tool(
        tools["verify_identity"], phone=phone, nid_last4=nid_last4, dob=dob
    )
    if not identity.get("verified"):
        raise HandoffError("KYC verification failed; cannot hand off to dispute resolution")
    coord.handoff(
        "dispute_resolution",
        summary=f"Identity verified for {phone}; proceed with dispute resolution for {txn_id}.",
        verified_facts={
            "phone": phone,
            "txn_id": txn_id,
            "kyc_verified": "true",
            "nid_last4": nid_last4,
            "dob": dob,
        },
        required_kyc_keys=("phone", "txn_id", "kyc_verified"),
    )

    # 3) Dispute resolution: mutate the same shared DB.
    dispute = coord.call_tool(
        tools["create_dispute"],
        phone=phone,
        txn_id=txn_id,
        reason=reason,
        nid_last4=nid_last4,
        dob=dob,
    )

    # Consistency proof: the DB object is the same one we were given and now
    # contains the dispute recorded by the dispute-resolution agent.
    coord.assert_shared_db(db)
    dispute_key = dispute.get("dispute_id") or dispute.get("ticket") or (dispute.get("dispute") or {}).get("ticket")
    disputes = [
        d
        for d in db.get("disputes", [])
        if dispute_key and (d.get("dispute_id") == dispute_key or d.get("ticket") == dispute_key)
    ]
    return {
        "ok": True,
        "active_agent": coord.active_agent,
        "handoffs": [h.__dict__ for h in coord.handoffs],
        "tool_log": coord.tool_log,
        "account": account,
        "transaction": txn,
        "identity": identity,
        "dispute": dispute,
        "dispute_in_shared_db": bool(disputes),
        "shared_db_object_identity": id(db),
    }

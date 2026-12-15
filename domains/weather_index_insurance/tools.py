"""Weather-index insurance tools (synthetic)."""

from __future__ import annotations

from typing import Any, Literal

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


class FarmerArgs(BaseModel):
    farmer_id: str


class PolicyArgs(BaseModel):
    policy_id: str


class _Kyc(BaseModel):
    farmer_id: str
    nid_last4: str
    dob: str


class ClaimArgs(_Kyc):
    policy_id: str
    event_type: Literal["flood", "drought", "cyclone"]
    observed_index: int = Field(ge=0, le=200)


def _farmer(db, fid):
    for f in db.get("farmers", []):
        if f["farmer_id"] == fid:
            return f
    raise ToolError(f"no farmer {fid}")


def _policy(db, pid):
    for p in db.get("policies", []):
        if p["policy_id"] == pid:
            return p
    raise ToolError(f"no policy {pid}")


def _kyc(db, args):
    f = _farmer(db, args.farmer_id)
    if f["nid_last4"] != args.nid_last4 or f["dob"] != args.dob:
        raise ToolError("KYC verification failed")
    return f


@tool(READ, "get_farmer", description="Fetch farmer profile (masked).", description_bn="কৃষকের প্রোফাইল দেখুন।", mutating=False)
def get_farmer(db: dict[str, Any], args: FarmerArgs) -> dict[str, Any]:
    f = _farmer(db, args.farmer_id)
    return {"farmer_id": f["farmer_id"], "name": f["name"], "district": f["district"], "status": f["status"]}


@tool(READ, "get_policy", description="Fetch weather-index insurance policy.", description_bn="আবহাওয়া-সূচক বীমা পলিসি দেখুন।", mutating=False)
def get_policy(db: dict[str, Any], args: PolicyArgs) -> dict[str, Any]:
    return dict(_policy(db, args.policy_id))


@tool(READ, "list_policies", description="List policies for a farmer.", description_bn="কৃষকের পলিসির তালিকা দেখুন।", mutating=False)
def list_policies(db: dict[str, Any], args: FarmerArgs) -> dict[str, Any]:
    _farmer(db, args.farmer_id)
    rows = [dict(p) for p in db.get("policies", []) if p["farmer_id"] == args.farmer_id]
    return {"farmer_id": args.farmer_id, "policies": rows, "count": len(rows)}


@tool(WRITE, "file_weather_claim", description="File weather-index claim after KYC. Approved when observed_index >= trigger_index.", description_bn="কেওয়াইসির পর আবহাওয়া-সূচক দাবি করুন।", mutating=True)
def file_weather_claim(db: dict[str, Any], args: ClaimArgs) -> dict[str, Any]:
    f = _kyc(db, args)
    p = _policy(db, args.policy_id)
    if p["farmer_id"] != f["farmer_id"]:
        raise ToolError("policy does not belong to this farmer")
    if p["status"] != "active":
        raise ToolError(f"policy is {p['status']}")
    if args.event_type != p["covered_event"]:
        raise ToolError(f"policy covers {p['covered_event']}, not {args.event_type}")
    for c in db.get("claims", []):
        if c["policy_id"] == p["policy_id"] and c["status"] in {"approved", "paid"}:
            raise ToolError("claim already filed for this policy")
    p["observed_index"] = int(args.observed_index)
    approved = int(args.observed_index) >= int(p["trigger_index"])
    db["counters"]["claim"] += 1
    cid = f"CLM-{db['counters']['claim']}"
    rec = {"claim_id": cid, "policy_id": p["policy_id"], "farmer_id": f["farmer_id"], "event_type": args.event_type, "observed_index": int(args.observed_index), "trigger_index": int(p["trigger_index"]), "payout_bdt": int(p["payout_bdt"]) if approved else 0, "status": "approved" if approved else "rejected"}
    db.setdefault("claims", []).append(rec)
    return {"ok": True, **rec}


TOOLS.update(READ)
TOOLS.update(WRITE)
__all__ = ["READ", "TOOLS", "WRITE"]

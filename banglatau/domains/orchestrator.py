"""Multi-domain orchestrator environment for BanglaTau v3.0.

Mounts multiple domains (``mfs``, ``fcommerce``, ``bank``, ``telecom``) into a
single executable state dictionary with:

* linked customer identifiers (``customer_nid``, ``phone_number``, ``tx_reference``),
* atomic state snapshots and deterministic rollback,
* cross-domain policy enforcement tools (KYC tier/velocity checks, 72h settlement
  holds, SIM-swap security locks, cross-domain payment disputes, and atomic
  multi-step transfers with rollback).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from banglatau.domain_api import ToolError, ToolSpec, tool
from banglatau.domains import DOMAINS, Domain, load_domain
from banglatau.hashing import db_hash

__all__ = [
    "CROSS_DOMAIN_TOOLS",
    "CustomerLink",
    "MultiDomainEnvironment",
    "StateSnapshot",
]

CROSS_READ: dict[str, ToolSpec] = {}
CROSS_WRITE: dict[str, ToolSpec] = {}
CROSS_DOMAIN_TOOLS: dict[str, ToolSpec] = {}

_KYC_TIER_LIMITS: dict[str, dict[str, int]] = {
    "unverified": {"daily_send_limit": 0, "velocity_72h_limit": 0},
    "basic": {"daily_send_limit": 10000, "velocity_72h_limit": 25000},
    "standard": {"daily_send_limit": 25000, "velocity_72h_limit": 100000},
    "verified": {"daily_send_limit": 50000, "velocity_72h_limit": 250000},
}


@dataclass(frozen=True)
class CustomerLink:
    """Canonical identity link bridging a customer across mounted domains."""

    customer_nid: str
    name: str
    nid_last4: str
    dob: str
    phone_number: str
    mfs_phone: str | None = None
    bank_customer_id: str | None = None
    bank_account_nos: tuple[str, ...] = ()
    bank_phone: str | None = None
    fcommerce_customer_id: str | None = None
    fcommerce_phone: str | None = None
    telecom_msisdn: str | None = None
    tx_references: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "customer_nid": self.customer_nid,
            "name": self.name,
            "nid_last4": self.nid_last4,
            "dob": self.dob,
            "phone_number": self.phone_number,
            "mfs_phone": self.mfs_phone,
            "bank_customer_id": self.bank_customer_id,
            "bank_account_nos": list(self.bank_account_nos),
            "bank_phone": self.bank_phone,
            "fcommerce_customer_id": self.fcommerce_customer_id,
            "fcommerce_phone": self.fcommerce_phone,
            "telecom_msisdn": self.telecom_msisdn,
            "tx_references": list(self.tx_references),
        }


@dataclass(frozen=True)
class StateSnapshot:
    """Immutable snapshot of multi-domain state."""

    snapshot_id: str
    state_hash: str
    payload: dict[str, Any] = field(repr=False)


# --------------------------------------------------------------------------- #
# Cross-domain link & initial state builder
# --------------------------------------------------------------------------- #


def _build_initial_cross_state(dbs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Deterministically link customer identifiers across mounted domain DBs."""
    mfs_accounts = dbs.get("mfs", {}).get("accounts", [])
    mfs_txns = dbs.get("mfs", {}).get("transactions", [])
    bank_customers = dbs.get("bank", {}).get("customers", [])
    bank_accounts = dbs.get("bank", {}).get("accounts", [])
    bank_txns = dbs.get("bank", {}).get("transactions", [])
    fc_customers = dbs.get("fcommerce", {}).get("customers", [])
    fc_orders = dbs.get("fcommerce", {}).get("orders", [])
    tel_subs = dbs.get("telecom", {}).get("subscribers", [])
    tel_bills = dbs.get("telecom", {}).get("bills", [])

    # Index by customer name (consistent across the 4 synthetic DBs)
    bank_by_name = {c["name"]: c for c in bank_customers}
    fc_by_name = {c["name"]: c for c in fc_customers}
    tel_by_name = {s["name"]: s for s in tel_subs}

    links: list[dict[str, Any]] = []
    kyc_profiles: dict[str, dict[str, Any]] = {}

    for acc in mfs_accounts:
        name = str(acc["name"])
        b_cust = bank_by_name.get(name)
        f_cust = fc_by_name.get(name)
        t_sub = tel_by_name.get(name)

        # Prefer Bank/Telecom NID when present so NID matches high-trust KYC records;
        # fall back to MFS NID for customers without a bank profile.
        nid_last4 = str(b_cust["nid_last4"]) if b_cust else str(acc["nid_last4"])
        dob = str(b_cust["dob"]) if b_cust else str(acc["dob"])
        customer_nid = f"NID-{dob.replace('-', '')}-{nid_last4}"

        b_cid = str(b_cust["customer_id"]) if b_cust else None
        b_accts = tuple(
            str(a["account_no"]) for a in bank_accounts if b_cid and a["customer_id"] == b_cid
        )
        f_cid = str(f_cust["customer_id"]) if f_cust else None
        t_msisdn = str(t_sub["msisdn"]) if t_sub else None
        mfs_phone = str(acc["phone"])

        refs: list[str] = []
        for txn in mfs_txns:
            if txn.get("from") == mfs_phone or txn.get("to") == mfs_phone:
                refs.append(str(txn["txn_id"]))
        for order in fc_orders:
            if f_cid and order.get("customer_id") == f_cid:
                refs.append(str(order["order_id"]))
        for btxn in bank_txns:
            if btxn.get("account_no") in b_accts:
                refs.append(str(btxn["txn_id"]))
        for bill in tel_bills:
            if t_msisdn and bill.get("msisdn") == t_msisdn:
                refs.append(str(bill["bill_id"]))

        link = CustomerLink(
            customer_nid=customer_nid,
            name=name,
            nid_last4=nid_last4,
            dob=dob,
            phone_number=mfs_phone,
            mfs_phone=mfs_phone,
            bank_customer_id=b_cid,
            bank_account_nos=b_accts,
            bank_phone=str(b_cust["phone"]) if b_cust else None,
            fcommerce_customer_id=f_cid,
            fcommerce_phone=str(f_cust["phone"]) if f_cust else None,
            telecom_msisdn=t_msisdn,
            tx_references=tuple(sorted(set(refs))),
        )
        links.append(link.as_dict())

        # Determine initial KYC tier and 72h velocity state
        if not acc.get("kyc_verified", False):
            tier = "unverified"
            v_used = 0
        elif int(acc.get("daily_send_limit", 25000)) >= 50000:
            tier = "verified"
            v_used = int(acc.get("sent_today", 0))
        else:
            tier = "standard"
            v_used = int(acc.get("sent_today", 0))
        kyc_profiles[mfs_phone] = {
            "phone": mfs_phone,
            "customer_nid": customer_nid,
            "tier": tier,
            "daily_send_limit": int(acc.get("daily_send_limit", 25000)),
            "velocity_72h_limit": _KYC_TIER_LIMITS[tier]["velocity_72h_limit"],
            "velocity_72h_used": v_used,
            "kyc_verified": bool(acc.get("kyc_verified", False)),
        }

    # Pre-seed realistic initial 72-hour settlement holds and SIM-swap telemetry
    settlement_holds: list[dict[str, Any]] = [
        {
            "hold_id": "HOLD-0001",
            "phone_number": "01000000102",
            "customer_nid": "NID-19851103-7734",
            "tx_reference": "T9950",
            "amount": 10000,
            "reason": "high_value_bank_to_mfs_settlement",
            "hold_hours": 72,
            "status": "active",
            "created_at": "2026-11-27T18:00:00",
        },
        {
            "hold_id": "HOLD-0002",
            "phone_number": "01000000109",
            "customer_nid": "NID-19880921-9012",
            "tx_reference": "O1019",
            "amount": 1570,
            "reason": "merchant_escrow_settlement_window",
            "hold_hours": 72,
            "status": "active",
            "created_at": "2026-11-28T08:00:00",
        },
    ]

    sim_swap_locks: list[dict[str, Any]] = [
        {
            "lock_id": "SIMLOCK-0001",
            "customer_nid": "NID-19970316-7128",
            "msisdn": None,
            "mfs_phone": "01000000111",
            "bank_customer_id": None,
            "reason": "suspected_sim_swap_freeze",
            "gd_number": "",
            "status": "active",
            "lock_hours": 48,
        }
    ]

    return {
        "customer_links": links,
        "kyc_profiles": kyc_profiles,
        "settlement_holds": settlement_holds,
        "sim_swap_locks": sim_swap_locks,
        "cross_disputes": [],
        "rollback_log": [],
        "_active_snapshots": {},
        "counters": {"hold": 2, "lock": 1, "dispute": 0, "snap": 0, "tx": 0},
    }


# --------------------------------------------------------------------------- #
# Helper lookup utilities inside cross_domain tools
# --------------------------------------------------------------------------- #


def _cross(db: dict[str, Any]) -> dict[str, Any]:
    cross: dict[str, Any] = db["cross_domain"]
    return cross


def _domains_map(db: dict[str, Any]) -> dict[str, dict[str, Any]]:
    doms: dict[str, dict[str, Any]] = db["domains"]
    return doms


def _next_cross_id(db: dict[str, Any], key: str, prefix: str, width: int = 4) -> str:
    counters = _cross(db)["counters"]
    counters[key] += 1
    return f"{prefix}{counters[key]:0{width}d}"


def _find_link(
    db: dict[str, Any],
    *,
    customer_nid: str | None = None,
    phone_number: str | None = None,
    tx_reference: str | None = None,
) -> dict[str, Any]:
    links: list[dict[str, Any]] = _cross(db)["customer_links"]
    for link in links:
        if customer_nid and link["customer_nid"] == customer_nid:
            return link
        if phone_number and phone_number in {
            link.get("phone_number"),
            link.get("mfs_phone"),
            link.get("bank_phone"),
            link.get("fcommerce_phone"),
            link.get("telecom_msisdn"),
        }:
            return link
        if tx_reference and tx_reference in link.get("tx_references", []):
            return link
    raise ToolError(
        f"no linked customer found for nid={customer_nid!r}, phone={phone_number!r}, tx={tx_reference!r}"
    )


def _mfs_account(db: dict[str, Any], phone: str) -> dict[str, Any]:
    mfs_db = _domains_map(db).get("mfs")
    if mfs_db is None:
        raise ToolError("mfs domain is not mounted")
    accounts: list[dict[str, Any]] = mfs_db["accounts"]
    for acc in accounts:
        if acc["phone"] == phone:
            return acc
    raise ToolError(f"no Shapla Pay account found for {phone}")


# --------------------------------------------------------------------------- #
# Cross-domain tool argument models & tool definitions
# --------------------------------------------------------------------------- #


class ResolveLinkArgs(BaseModel):
    customer_nid: str | None = Field(default=None, description="Canonical customer NID, e.g. NID-19910412-4821")
    phone_number: str | None = Field(default=None, description="Any linked phone number across domains")
    tx_reference: str | None = Field(default=None, description="Transaction, order, or bill reference")


class CheckKycTierArgs(BaseModel):
    phone_number: str = Field(description="Shapla Pay wallet number or linked phone")


class UpgradeKycTierArgs(BaseModel):
    phone_number: str = Field(description="Shapla Pay wallet number")
    nid_last4: str = Field(description="Last 4 digits of NID")
    dob: str = Field(description="Date of birth YYYY-MM-DD")
    target_tier: Literal["basic", "standard", "verified"] = Field(description="Target KYC tier")


class PlaceSettlementHoldArgs(BaseModel):
    phone_number: str = Field(description="Shapla Pay wallet number")
    tx_reference: str = Field(description="Linked transaction or order reference")
    amount: int = Field(ge=1, description="Amount held in BDT")
    reason: str = Field(description="Hold reason code")


class ReleaseSettlementHoldArgs(BaseModel):
    hold_id: str = Field(description="Settlement hold id, e.g. HOLD-0001")
    nid_last4: str = Field(description="Last 4 digits of NID")
    dob: str = Field(description="Date of birth YYYY-MM-DD")


class SimSwapStatusArgs(BaseModel):
    phone_number: str = Field(description="Linked phone number or MSISDN")


class ApplySimSwapLockArgs(BaseModel):
    msisdn: str = Field(description="Megh Telecom mobile number")
    nid_last4: str = Field(description="Last 4 digits of NID")
    dob: str = Field(description="Date of birth YYYY-MM-DD")
    reason: str = Field(description="Security reason, e.g. lost_phone or unauthorized_sim_swap")
    block_bank_card: bool = Field(default=False, description="Also block linked Kodom Bank card")


class ClearSimSwapLockArgs(BaseModel):
    lock_id: str = Field(description="SIM-swap lock id, e.g. SIMLOCK-0001")
    nid_last4: str = Field(description="Last 4 digits of NID")
    dob: str = Field(description="Date of birth YYYY-MM-DD")
    gd_number: str = Field(description="Verified General Diary (GD) reference")


class CrossPaymentDisputeArgs(BaseModel):
    phone_number: str = Field(description="Customer linked phone number")
    order_id: str = Field(description="KenaBazaar order id")
    tx_reference: str = Field(description="Shapla Pay txn id or Kodom Bank txn id")
    nid_last4: str = Field(description="Last 4 digits of NID")
    dob: str = Field(description="Date of birth YYYY-MM-DD")
    reason: Literal["double_charge", "undelivered_prepaid", "refund_not_settled", "unauthorized"] = Field(
        description="Cross-domain dispute reason"
    )


class SnapshotArgs(BaseModel):
    label: str = Field(default="checkpoint", description="Optional snapshot label")


class RollbackArgs(BaseModel):
    snapshot_id: str = Field(description="Snapshot id returned by create_snapshot")


class AtomicBankToMfsArgs(BaseModel):
    bank_customer_id: str = Field(description="Kodom Bank customer id")
    account_no: str = Field(description="Kodom Bank account number")
    mfs_phone: str = Field(description="Target Shapla Pay wallet number")
    nid_last4: str = Field(description="Last 4 digits of NID")
    dob: str = Field(description="Date of birth YYYY-MM-DD")
    amount: int = Field(ge=1, description="Amount in BDT")


class AtomicMfsPayBillArgs(BaseModel):
    mfs_phone: str = Field(description="Shapla Pay wallet number")
    msisdn: str = Field(description="Megh Telecom MSISDN")
    bill_id: str = Field(description="Megh Telecom bill id")
    nid_last4: str = Field(description="Last 4 digits of NID")
    dob: str = Field(description="Date of birth YYYY-MM-DD")
    amount: int = Field(ge=1, description="Bill amount in BDT")


@tool(
    CROSS_READ,
    "resolve_customer_link",
    description="Resolve linked customer identifiers (customer_nid, phone numbers, tx references) across domains.",
    description_bn="সব ডোমেইনে গ্রাহকের সংযুক্ত পরিচয় (NID, ফোন নম্বর, লেনদেন রেফারেন্স) খুঁজুন।",
    mutating=False,
)
def resolve_customer_link(db: dict[str, Any], args: ResolveLinkArgs) -> dict[str, Any]:
    if not (args.customer_nid or args.phone_number or args.tx_reference):
        raise ToolError("provide at least one of customer_nid, phone_number, or tx_reference")
    link = _find_link(
        db,
        customer_nid=args.customer_nid,
        phone_number=args.phone_number,
        tx_reference=args.tx_reference,
    )
    return dict(link)


@tool(
    CROSS_READ,
    "check_kyc_tier",
    description="Inspect a wallet's KYC tier, 72-hour velocity limit/usage, and active settlement holds.",
    description_bn="ওয়ালেটের কেওয়াইসি টায়ার, ৭২ ঘণ্টার ভেলোসিটি সীমা ও সক্রিয় সেটেলমেন্ট হোল্ড দেখুন।",
    mutating=False,
)
def check_kyc_tier(db: dict[str, Any], args: CheckKycTierArgs) -> dict[str, Any]:
    link = _find_link(db, phone_number=args.phone_number)
    mfs_phone = link.get("mfs_phone") or args.phone_number
    profile = _cross(db)["kyc_profiles"].get(mfs_phone)
    if profile is None:
        raise ToolError(f"no KYC profile for {args.phone_number}")
    holds = [
        h
        for h in _cross(db)["settlement_holds"]
        if h["phone_number"] == mfs_phone and h["status"] == "active"
    ]
    return {
        **profile,
        "velocity_72h_remaining": max(
            0, int(profile["velocity_72h_limit"]) - int(profile["velocity_72h_used"])
        ),
        "active_holds": holds,
    }


@tool(
    CROSS_WRITE,
    "upgrade_kyc_tier",
    description="Upgrade a Shapla Pay wallet's KYC tier using linked Kodom Bank full-KYC verification.",
    description_bn="কদম ব্যাংকের পূর্ণ কেওয়াইসি যাচাইয়ের মাধ্যমে শাপলা পে ওয়ালেটের কেওয়াইসি টায়ার আপগ্রেড করুন।",
    mutating=True,
)
def upgrade_kyc_tier(db: dict[str, Any], args: UpgradeKycTierArgs) -> dict[str, Any]:
    link = _find_link(db, phone_number=args.phone_number)
    mfs_phone = link.get("mfs_phone") or args.phone_number
    acc = _mfs_account(db, mfs_phone)
    bank_db = _domains_map(db).get("bank")
    bank_cust = None
    if bank_db and link.get("bank_customer_id"):
        bank_cust = next(
            (c for c in bank_db["customers"] if c["customer_id"] == link["bank_customer_id"]),
            None,
        )
    # Accept either MFS NID+DOB or linked Bank NID+DOB
    mfs_match = acc["nid_last4"] == args.nid_last4 and acc["dob"] == args.dob
    bank_match = (
        bank_cust is not None
        and bank_cust["nid_last4"] == args.nid_last4
        and bank_cust["dob"] == args.dob
    )
    if not (mfs_match or bank_match):
        raise ToolError("identity verification failed against both MFS and Bank records")
    if bank_cust is None or bank_cust.get("kyc") != "full":
        raise ToolError("linked Kodom Bank customer does not have full KYC")
    limits = _KYC_TIER_LIMITS[args.target_tier]
    acc["kyc_verified"] = True
    acc["daily_send_limit"] = limits["daily_send_limit"]
    profile = _cross(db)["kyc_profiles"][mfs_phone]
    profile["tier"] = args.target_tier
    profile["kyc_verified"] = True
    profile["daily_send_limit"] = limits["daily_send_limit"]
    profile["velocity_72h_limit"] = limits["velocity_72h_limit"]
    return {"ok": True, "phone": mfs_phone, "profile": dict(profile)}


@tool(
    CROSS_WRITE,
    "place_settlement_hold",
    description="Place a 72-hour settlement hold on a cross-domain transaction.",
    description_bn="ক্রস-ডোমেইন লেনদেনে ৭২ ঘণ্টার সেটেলমেন্ট হোল্ড আরোপ করুন।",
    mutating=True,
)
def place_settlement_hold(db: dict[str, Any], args: PlaceSettlementHoldArgs) -> dict[str, Any]:
    link = _find_link(db, phone_number=args.phone_number)
    mfs_phone = link.get("mfs_phone") or args.phone_number
    hold_id = _next_cross_id(db, "hold", "HOLD-")
    hold = {
        "hold_id": hold_id,
        "phone_number": mfs_phone,
        "customer_nid": link["customer_nid"],
        "tx_reference": args.tx_reference,
        "amount": args.amount,
        "reason": args.reason,
        "hold_hours": 72,
        "status": "active",
        "created_at": "2026-11-28T10:00:00",
    }
    _cross(db)["settlement_holds"].append(hold)
    return {"ok": True, "hold_id": hold_id, "hold": hold}


@tool(
    CROSS_WRITE,
    "release_settlement_hold",
    description="Release an active 72-hour settlement hold after NID/DOB verification and KYC check.",
    description_bn="NID ও জন্মতারিখ এবং কেওয়াইসি যাচাই করে সক্রিয় ৭২ ঘণ্টার সেটেলমেন্ট হোল্ড ছাড়ুন।",
    mutating=True,
)
def release_settlement_hold(db: dict[str, Any], args: ReleaseSettlementHoldArgs) -> dict[str, Any]:
    hold = next(
        (h for h in _cross(db)["settlement_holds"] if h["hold_id"] == args.hold_id),
        None,
    )
    if hold is None:
        raise ToolError(f"no settlement hold {args.hold_id}")
    if hold["status"] != "active":
        raise ToolError(f"hold {args.hold_id} is already {hold['status']}")
    acc = _mfs_account(db, hold["phone_number"])
    link = _find_link(db, phone_number=hold["phone_number"])
    if not acc.get("kyc_verified"):
        raise ToolError("cannot release 72h settlement hold while MFS KYC is unverified")
    nid_ok = (acc["nid_last4"] == args.nid_last4 and acc["dob"] == args.dob) or (
        link["nid_last4"] == args.nid_last4 and link["dob"] == args.dob
    )
    if not nid_ok:
        raise ToolError("identity check failed: NID last-4 or DOB does not match")
    if acc.get("status") == "frozen":
        raise ToolError("cannot release settlement hold while wallet is frozen under security lock")
    hold["status"] = "released"
    return {"ok": True, "hold_id": hold["hold_id"], "hold": hold}


@tool(
    CROSS_READ,
    "check_sim_swap_status",
    description="Check Megh Telecom SIM status and any linked Shapla Pay / Kodom Bank SIM-swap security locks.",
    description_bn="মেঘ টেলিকমের সিম অবস্থা এবং শাপলা পে/কদম ব্যাংকের সিম-সোয়াপ নিরাপত্তা লক দেখুন।",
    mutating=False,
)
def check_sim_swap_status(db: dict[str, Any], args: SimSwapStatusArgs) -> dict[str, Any]:
    link = _find_link(db, phone_number=args.phone_number)
    locks = [
        lk
        for lk in _cross(db)["sim_swap_locks"]
        if lk["customer_nid"] == link["customer_nid"]
        or lk.get("mfs_phone") == link.get("mfs_phone")
        or (link.get("telecom_msisdn") and lk.get("msisdn") == link.get("telecom_msisdn"))
    ]
    tel_status = None
    tel_db = _domains_map(db).get("telecom")
    if tel_db and link.get("telecom_msisdn"):
        sub = next(
            (s for s in tel_db["subscribers"] if s["msisdn"] == link["telecom_msisdn"]),
            None,
        )
        tel_status = sub["status"] if sub else None
    mfs_status = None
    mfs_db = _domains_map(db).get("mfs")
    if mfs_db and link.get("mfs_phone"):
        acc = next((a for a in mfs_db["accounts"] if a["phone"] == link["mfs_phone"]), None)
        mfs_status = acc["status"] if acc else None
    return {
        "customer_nid": link["customer_nid"],
        "telecom_msisdn": link.get("telecom_msisdn"),
        "telecom_status": tel_status,
        "mfs_phone": link.get("mfs_phone"),
        "mfs_status": mfs_status,
        "active_locks": [lk for lk in locks if lk["status"] == "active"],
    }


@tool(
    CROSS_WRITE,
    "apply_sim_swap_lock",
    description=(
        "Block the Megh Telecom SIM, freeze the linked Shapla Pay wallet, and optionally "
        "block the Kodom Bank card due to a SIM-swap / lost-phone security event."
    ),
    description_bn=(
        "সিম-সোয়াপ বা ফোন হারানোর নিরাপত্তা ঝুঁকিতে মেঘ টেলিকম সিম ব্লক, শাপলা পে ওয়ালেট "
        "ফ্রিজ এবং প্রয়োজনে কদম ব্যাংক কার্ড ব্লক করুন।"
    ),
    mutating=True,
)
def apply_sim_swap_lock(db: dict[str, Any], args: ApplySimSwapLockArgs) -> dict[str, Any]:
    link = _find_link(db, phone_number=args.msisdn)
    tel_db = _domains_map(db).get("telecom")
    if tel_db is None:
        raise ToolError("telecom domain is not mounted")
    sub = next((s for s in tel_db["subscribers"] if s["msisdn"] == args.msisdn), None)
    if sub is None:
        raise ToolError(f"no Megh Telecom subscriber {args.msisdn}")
    if sub["nid_last4"] != args.nid_last4 or sub["dob"] != args.dob:
        raise ToolError("identity check failed: NID last-4 or date of birth does not match")
    if sub["status"] != "blocked":
        sub["status"] = "blocked"

    mfs_frozen = False
    mfs_phone = link.get("mfs_phone")
    mfs_db = _domains_map(db).get("mfs")
    if mfs_db and mfs_phone:
        acc = next((a for a in mfs_db["accounts"] if a["phone"] == mfs_phone), None)
        if acc is not None:
            acc["status"] = "frozen"
            mfs_frozen = True

    blocked_cards: list[str] = []
    bank_db = _domains_map(db).get("bank")
    if args.block_bank_card and bank_db and link.get("bank_customer_id"):
        for card in bank_db["cards"]:
            if card["customer_id"] == link["bank_customer_id"] and card["status"] == "active":
                card["status"] = "blocked"
                blocked_cards.append(str(card["card_no"]))

    lock_id = _next_cross_id(db, "lock", "SIMLOCK-")
    lock = {
        "lock_id": lock_id,
        "customer_nid": link["customer_nid"],
        "msisdn": args.msisdn,
        "mfs_phone": mfs_phone,
        "bank_customer_id": link.get("bank_customer_id"),
        "reason": args.reason,
        "gd_number": "",
        "status": "active",
        "lock_hours": 48,
    }
    _cross(db)["sim_swap_locks"].append(lock)
    return {
        "ok": True,
        "lock_id": lock_id,
        "telecom_status": sub["status"],
        "mfs_frozen": mfs_frozen,
        "blocked_cards": blocked_cards,
    }


@tool(
    CROSS_WRITE,
    "clear_sim_swap_lock",
    description="Clear an active SIM-swap security lock and unfreeze the Shapla Pay wallet after GD verification.",
    description_bn="জিডি নম্বর ও পরিচয় যাচাই করে সিম-সোয়াপ নিরাপত্তা লক তুলে শাপলা পে ওয়ালেট সক্রিয় করুন।",
    mutating=True,
)
def clear_sim_swap_lock(db: dict[str, Any], args: ClearSimSwapLockArgs) -> dict[str, Any]:
    if not args.gd_number.strip():
        raise ToolError("a General Diary (GD) number is required to clear a SIM-swap security lock")
    lock = next(
        (lk for lk in _cross(db)["sim_swap_locks"] if lk["lock_id"] == args.lock_id),
        None,
    )
    if lock is None:
        raise ToolError(f"no SIM-swap lock {args.lock_id}")
    if lock["status"] != "active":
        raise ToolError(f"lock {args.lock_id} is already {lock['status']}")
    link = _find_link(db, customer_nid=lock["customer_nid"])
    mfs_db = _domains_map(db).get("mfs")
    mfs_acc = (
        next((a for a in mfs_db["accounts"] if a["phone"] == lock["mfs_phone"]), None)
        if mfs_db and lock.get("mfs_phone")
        else None
    )
    nid_ok = (link["nid_last4"] == args.nid_last4 and link["dob"] == args.dob) or (
        mfs_acc is not None
        and mfs_acc["nid_last4"] == args.nid_last4
        and mfs_acc["dob"] == args.dob
    )
    if not nid_ok:
        raise ToolError("identity check failed: NID last-4 or DOB does not match")
    lock["status"] = "cleared"
    lock["gd_number"] = args.gd_number
    if mfs_acc is not None and mfs_acc["status"] == "frozen":
        mfs_acc["status"] = "active"
    return {"ok": True, "lock_id": lock["lock_id"], "status": "cleared", "gd_number": args.gd_number}


@tool(
    CROSS_WRITE,
    "file_cross_payment_dispute",
    description=(
        "Open a linked cross-domain payment dispute across KenaBazaar, Shapla Pay, and/or Kodom Bank. "
        "Verifies ownership, rejects COD orders, and links the payment transaction reference."
    ),
    description_bn=(
        "কেনাবাজার, শাপলা পে ও কদম ব্যাংকের মধ্যে সংযুক্ত পেমেন্ট বিরোধ খুলুন। "
        "মালিকানা যাচাই করে, সিওডি অর্ডার প্রত্যাখ্যান করে ও লেনদেন রেফারেন্স যুক্ত করে।"
    ),
    mutating=True,
)
def file_cross_payment_dispute(db: dict[str, Any], args: CrossPaymentDisputeArgs) -> dict[str, Any]:
    link = _find_link(db, phone_number=args.phone_number)
    fc_db = _domains_map(db).get("fcommerce")
    if fc_db is None:
        raise ToolError("fcommerce domain is not mounted")
    order = next((o for o in fc_db["orders"] if o["order_id"] == args.order_id), None)
    if order is None:
        raise ToolError(f"no order {args.order_id}")
    if order["customer_id"] != link.get("fcommerce_customer_id"):
        raise ToolError("order does not belong to this customer")
    if order["payment_method"] == "cod":
        raise ToolError("cash-on-delivery orders cannot open a digital payment dispute")

    # Verify identity against MFS or Bank
    mfs_acc = None
    if _domains_map(db).get("mfs") and link.get("mfs_phone"):
        mfs_acc = next(
            (a for a in _domains_map(db)["mfs"]["accounts"] if a["phone"] == link["mfs_phone"]),
            None,
        )
    nid_ok = (link["nid_last4"] == args.nid_last4 and link["dob"] == args.dob) or (
        mfs_acc is not None
        and mfs_acc["nid_last4"] == args.nid_last4
        and mfs_acc["dob"] == args.dob
    )
    if not nid_ok:
        raise ToolError("identity check failed: NID last-4 or DOB does not match")

    if any(d["order_id"] == args.order_id for d in _cross(db)["cross_disputes"]):
        raise ToolError(f"a cross-domain dispute already exists for {args.order_id}")

    dispute_id = _next_cross_id(db, "dispute", "XDSP-")
    dispute = {
        "dispute_id": dispute_id,
        "customer_nid": link["customer_nid"],
        "order_id": args.order_id,
        "tx_reference": args.tx_reference,
        "payment_method": order["payment_method"],
        "amount": order["total"],
        "reason": args.reason,
        "status": "open",
        "eta": "5 working days",
    }
    _cross(db)["cross_disputes"].append(dispute)
    return {"ok": True, "dispute_id": dispute_id, "dispute": dispute}


@tool(
    CROSS_WRITE,
    "create_snapshot",
    description="Capture an atomic snapshot of all mounted domain databases before multi-step mutations.",
    description_bn="বহু-ধাপের পরিবর্তনের আগে সব ডোমেইন ডেটাবেজের পারমাণবিক স্ন্যাপশট নিন।",
    mutating=True,
)
def create_snapshot(db: dict[str, Any], args: SnapshotArgs) -> dict[str, Any]:
    snap_id = _next_cross_id(db, "snap", "SNAP-")
    cross_copy = json.loads(json.dumps(_cross(db)))
    cross_copy.pop("_active_snapshots", None)
    payload = {
        "domains": json.loads(json.dumps(_domains_map(db))),
        "cross_domain": cross_copy,
    }
    _cross(db).setdefault("_active_snapshots", {})[snap_id] = {
        "label": args.label,
        "state_hash": db_hash(payload),
        "payload": payload,
    }
    return {"ok": True, "snapshot_id": snap_id, "state_hash": db_hash(payload)}


@tool(
    CROSS_WRITE,
    "rollback_to_snapshot",
    description="Atomically restore all mounted domains to a previously captured snapshot on partial failure.",
    description_bn="আংশিক ব্যর্থতায় সব ডোমেইন ডেটাবেজকে পূর্ববর্তী স্ন্যাপশটে ফিরিয়ে নিন।",
    mutating=True,
)
def rollback_to_snapshot(db: dict[str, Any], args: RollbackArgs) -> dict[str, Any]:
    snaps = _cross(db).get("_active_snapshots") or {}
    snap = snaps.get(args.snapshot_id)
    if snap is None:
        raise ToolError(f"no active snapshot {args.snapshot_id}")
    restored_domains = json.loads(json.dumps(snap["payload"]["domains"]))
    restored_cross = json.loads(json.dumps(snap["payload"]["cross_domain"]))
    remaining_snaps = {k: v for k, v in snaps.items() if k != args.snapshot_id}
    restored_cross["_active_snapshots"] = remaining_snaps
    # Note: reset snap counter to pre-snapshot value when rolling back cleanly
    db["domains"] = restored_domains
    db["cross_domain"] = restored_cross
    return {
        "ok": True,
        "rolled_back": True,
        "snapshot_id": args.snapshot_id,
        "restored_hash": snap["state_hash"],
    }


@tool(
    CROSS_WRITE,
    "atomic_bank_to_mfs",
    description=(
        "Atomically debit a Kodom Bank account and credit a Shapla Pay wallet. "
        "Automatically rolls back the bank debit if MFS KYC/status/cap checks fail."
    ),
    description_bn=(
        "কদম ব্যাংক হিসাব থেকে টাকা কেটে শাপলা পে ওয়ালেটে যোগ করুন। "
        "শাপলা পে কেওয়াইসি/অবস্থা/সীমা ব্যর্থ হলে ব্যাংকের কাটা টাকা স্বয়ংক্রিয়ভাবে ফেরত আসে।"
    ),
    mutating=True,
)
def atomic_bank_to_mfs(db: dict[str, Any], args: AtomicBankToMfsArgs) -> dict[str, Any]:
    # Capture pre-transaction snapshot
    pre_domains = json.loads(json.dumps(_domains_map(db)))
    pre_cross = json.loads(json.dumps(_cross(db)))

    bank_db = _domains_map(db).get("bank")
    mfs_db = _domains_map(db).get("mfs")
    if bank_db is None or mfs_db is None:
        raise ToolError("both bank and mfs domains must be mounted")

    try:
        cust = next(
            (c for c in bank_db["customers"] if c["customer_id"] == args.bank_customer_id),
            None,
        )
        if cust is None:
            raise ToolError(f"no customer {args.bank_customer_id}")
        if cust["nid_last4"] != args.nid_last4 or cust["dob"] != args.dob:
            raise ToolError("bank identity verification failed")
        acct = next((a for a in bank_db["accounts"] if a["account_no"] == args.account_no), None)
        if acct is None or acct["customer_id"] != args.bank_customer_id:
            raise ToolError(f"account {args.account_no} not owned by {args.bank_customer_id}")
        if acct["status"] != "active":
            raise ToolError(f"bank account {args.account_no} is {acct['status']}")
        if acct["balance"] - args.amount < acct["min_balance"]:
            raise ToolError("bank minimum balance breach")

        # Debit Bank first
        acct["balance"] -= args.amount
        bank_db["counters"]["txn"] += 1
        bank_txn_id = f"TXN-{bank_db['counters']['txn']:04d}"
        bank_db["transactions"].append(
            {
                "txn_id": bank_txn_id,
                "account_no": args.account_no,
                "type": "transfer_out",
                "amount": args.amount,
                "fee": 0,
                "at": bank_db["meta"]["today"],
                "status": "completed",
                "counterparty": f"MFS-{args.mfs_phone}",
                "note": "atomic bank to mfs",
            }
        )

        # Now validate & credit MFS
        mfs_acc = next((a for a in mfs_db["accounts"] if a["phone"] == args.mfs_phone), None)
        if mfs_acc is None:
            raise ToolError(f"no Shapla Pay account {args.mfs_phone}")
        if mfs_acc["status"] != "active":
            raise ToolError(f"Shapla Pay account {args.mfs_phone} is {mfs_acc['status']}")
        if not mfs_acc["kyc_verified"]:
            raise ToolError("Shapla Pay KYC is incomplete; rolling back bank debit")
        cap = int(mfs_db["fee_schedule"]["add_money_per_txn_cap"])
        if args.amount > cap:
            raise ToolError(f"amount {args.amount} exceeds MFS per-txn cap {cap}")

        mfs_acc["balance"] += args.amount
        mfs_db["counters"]["txn"] += 1
        mfs_txn_id = f"T{mfs_db['counters']['txn']:04d}"
        mfs_db["transactions"].append(
            {
                "txn_id": mfs_txn_id,
                "type": "add_money",
                "from": f"BANK-{args.account_no}",
                "to": args.mfs_phone,
                "amount": args.amount,
                "fee": 0,
                "status": "completed",
                "at": "2026-11-28T10:00:00",
                "note": "atomic bank to mfs",
            }
        )
        return {
            "ok": True,
            "rolled_back": False,
            "bank_txn_id": bank_txn_id,
            "mfs_txn_id": mfs_txn_id,
            "bank_balance": acct["balance"],
            "mfs_balance": mfs_acc["balance"],
        }
    except ToolError as exc:
        db["domains"] = pre_domains
        db["cross_domain"] = pre_cross
        _cross(db)["rollback_log"].append(
            {
                "operation": "atomic_bank_to_mfs",
                "account_no": args.account_no,
                "mfs_phone": args.mfs_phone,
                "amount": args.amount,
                "reason": str(exc),
            }
        )
        return {
            "ok": False,
            "rolled_back": True,
            "reason": str(exc),
            "bank_balance": next(
                a["balance"] for a in pre_domains["bank"]["accounts"] if a["account_no"] == args.account_no
            ),
        }


@tool(
    CROSS_WRITE,
    "atomic_mfs_pay_bill",
    description=(
        "Atomically debit a Shapla Pay wallet and settle a Megh Telecom bill. "
        "Rolls back the wallet debit if bill/subscriber validation fails."
    ),
    description_bn=(
        "শাপলা পে ওয়ালেট থেকে টাকা কেটে মেঘ টেলিকমের বিল পরিশোধ করুন। "
        "বিল বা গ্রাহক যাচাই ব্যর্থ হলে ওয়ালেটের কাটা টাকা ফেরত আসে।"
    ),
    mutating=True,
)
def atomic_mfs_pay_bill(db: dict[str, Any], args: AtomicMfsPayBillArgs) -> dict[str, Any]:
    pre_domains = json.loads(json.dumps(_domains_map(db)))
    pre_cross = json.loads(json.dumps(_cross(db)))

    mfs_db = _domains_map(db).get("mfs")
    tel_db = _domains_map(db).get("telecom")
    if mfs_db is None or tel_db is None:
        raise ToolError("both mfs and telecom domains must be mounted")

    try:
        mfs_acc = next((a for a in mfs_db["accounts"] if a["phone"] == args.mfs_phone), None)
        if mfs_acc is None:
            raise ToolError(f"no Shapla Pay account {args.mfs_phone}")
        if mfs_acc["status"] != "active":
            raise ToolError(f"Shapla Pay account is {mfs_acc['status']}")
        if not mfs_acc["kyc_verified"]:
            raise ToolError("Shapla Pay KYC incomplete")
        if mfs_acc["balance"] < args.amount:
            raise ToolError("insufficient MFS balance")
        if mfs_acc["sent_today"] + args.amount > mfs_acc["daily_send_limit"]:
            raise ToolError("daily send limit exceeded")

        # Debit MFS
        mfs_acc["balance"] -= args.amount
        mfs_acc["sent_today"] += args.amount
        mfs_db["counters"]["txn"] += 1
        mfs_txn_id = f"T{mfs_db['counters']['txn']:04d}"
        mfs_db["transactions"].append(
            {
                "txn_id": mfs_txn_id,
                "type": "bill_payment",
                "from": args.mfs_phone,
                "to": f"MEGH-{args.msisdn}",
                "amount": args.amount,
                "fee": 0,
                "status": "completed",
                "at": "2026-11-28T10:00:00",
                "note": f"bill {args.bill_id}",
            }
        )

        # Validate & settle telecom bill
        sub = next((s for s in tel_db["subscribers"] if s["msisdn"] == args.msisdn), None)
        if sub is None:
            raise ToolError(f"no Megh Telecom subscriber {args.msisdn}")
        if sub["status"] == "blocked":
            raise ToolError(f"telecom subscriber {args.msisdn} is blocked")
        bill = next((b for b in tel_db["bills"] if b["bill_id"] == args.bill_id), None)
        if bill is None:
            raise ToolError(f"no bill {args.bill_id}")
        if bill["msisdn"] != args.msisdn:
            raise ToolError("bill does not belong to this subscriber")
        if bill["status"] != "unpaid":
            raise ToolError(f"bill {args.bill_id} is already {bill['status']}")
        if args.amount != bill["amount"]:
            raise ToolError(f"bill must be paid in full: exact amount is {bill['amount']} BDT")

        bill["status"] = "paid"
        bill["paid_at"] = tel_db["meta"]["today"]
        bill["method"] = "shaplapay"
        return {
            "ok": True,
            "rolled_back": False,
            "mfs_txn_id": mfs_txn_id,
            "bill": dict(bill),
            "new_mfs_balance": mfs_acc["balance"],
        }
    except ToolError as exc:
        db["domains"] = pre_domains
        db["cross_domain"] = pre_cross
        _cross(db)["rollback_log"].append(
            {
                "operation": "atomic_mfs_pay_bill",
                "mfs_phone": args.mfs_phone,
                "msisdn": args.msisdn,
                "bill_id": args.bill_id,
                "amount": args.amount,
                "reason": str(exc),
            }
        )
        return {
            "ok": False,
            "rolled_back": True,
            "reason": str(exc),
            "mfs_balance": next(
                a["balance"] for a in pre_domains["mfs"]["accounts"] if a["phone"] == args.mfs_phone
            ),
        }


CROSS_DOMAIN_TOOLS.update(CROSS_READ)
CROSS_DOMAIN_TOOLS.update(CROSS_WRITE)


# --------------------------------------------------------------------------- #
# MultiDomainEnvironment
# --------------------------------------------------------------------------- #


def _wrap_domain_tool(domain_name: str, spec: ToolSpec) -> ToolSpec:
    """Wrap a single-domain ToolSpec so it operates on ``db['domains'][domain_name]``."""

    def _wrapped(combined_db: dict[str, Any], args: BaseModel) -> dict[str, Any]:
        sub_db = combined_db["domains"][domain_name]
        return spec.fn(sub_db, args)

    return ToolSpec(
        name=f"{domain_name}.{spec.name}",
        description=f"[{domain_name}] {spec.description}",
        description_bn=f"[{domain_name}] {spec.description_bn}",
        args_model=spec.args_model,
        fn=_wrapped,
        mutating=spec.mutating,
    )


def _wrap_cross_tool(spec: ToolSpec) -> ToolSpec:
    return ToolSpec(
        name=f"cross_domain.{spec.name}",
        description=f"[cross_domain] {spec.description}",
        description_bn=f"[cross_domain] {spec.description_bn}",
        args_model=spec.args_model,
        fn=spec.fn,
        mutating=spec.mutating,
    )


class MultiDomainEnvironment:
    """Mounts multiple BanglaTau domains simultaneously with atomic snapshots.

    Provides:
    - Linked customer identifiers across domains (``customer_nid``,
      ``phone_number``, ``tx_reference``)
    - Namespaced tools (``<domain>.<tool>`` and ``cross_domain.<tool>``)
    - Atomic snapshots (``snapshot()`` / ``restore()``) and ``execute_atomic()``
    - Canonical state hashing (``state_hash()``)
    """

    def __init__(
        self,
        domains: Sequence[str] = DOMAINS,
        *,
        root: Path | None = None,
    ) -> None:
        self.mounted_names: tuple[str, ...] = tuple(domains)
        self.root = root
        self.domains: dict[str, Domain] = {
            name: load_domain(name, root=root) for name in self.mounted_names
        }
        self._initial_dbs: dict[str, dict[str, Any]] = {
            name: dom.fresh_db() for name, dom in self.domains.items()
        }
        self._initial_cross: dict[str, Any] = _build_initial_cross_state(self._initial_dbs)

        self.dbs: dict[str, dict[str, Any]] = json.loads(json.dumps(self._initial_dbs))
        self.cross_state: dict[str, Any] = json.loads(json.dumps(self._initial_cross))
        self._snapshots: dict[str, StateSnapshot] = {}
        self._snap_seq = 0

        self.tools: dict[str, ToolSpec] = {}
        for dom_name, dom in self.domains.items():
            for spec in dom.tools.values():
                wrapped = _wrap_domain_tool(dom_name, spec)
                self.tools[wrapped.name] = wrapped
        for spec in CROSS_DOMAIN_TOOLS.values():
            wrapped = _wrap_cross_tool(spec)
            self.tools[wrapped.name] = wrapped

    @property
    def state(self) -> dict[str, Any]:
        return {"domains": self.dbs, "cross_domain": self.cross_state}

    def fresh_state(self) -> dict[str, Any]:
        """Return a fresh deep copy of the combined multi-domain state."""
        data: dict[str, Any] = json.loads(
            json.dumps({"domains": self._initial_dbs, "cross_domain": self._initial_cross})
        )
        return data

    def reset(self) -> dict[str, Any]:
        fresh = self.fresh_state()
        self.dbs = fresh["domains"]
        self.cross_state = fresh["cross_domain"]
        self._snapshots.clear()
        self._snap_seq = 0
        return self.state

    def state_hash(self) -> str:
        return db_hash(self.state)

    def snapshot(self) -> str:
        """Create an atomic snapshot of all mounted domain DBs and cross-domain state."""
        self._snap_seq += 1
        snap_id = f"env-snap-{self._snap_seq:04d}"
        payload: dict[str, Any] = json.loads(json.dumps(self.state))
        self._snapshots[snap_id] = StateSnapshot(
            snapshot_id=snap_id,
            state_hash=db_hash(payload),
            payload=payload,
        )
        return snap_id

    def restore(self, snapshot_id: str) -> str:
        """Restore all mounted domain DBs and cross-domain state from ``snapshot_id``."""
        snap = self._snapshots.get(snapshot_id)
        if snap is None:
            raise KeyError(f"unknown snapshot {snapshot_id!r}")
        restored: dict[str, Any] = json.loads(json.dumps(snap.payload))
        self.dbs = restored["domains"]
        self.cross_state = restored["cross_domain"]
        return snap.state_hash

    def resolve_customer(
        self,
        *,
        customer_nid: str | None = None,
        phone_number: str | None = None,
        tx_reference: str | None = None,
    ) -> CustomerLink:
        """Resolve a linked customer record across all mounted domains."""
        row = _find_link(
            self.state,
            customer_nid=customer_nid,
            phone_number=phone_number,
            tx_reference=tx_reference,
        )
        return CustomerLink(
            customer_nid=str(row["customer_nid"]),
            name=str(row["name"]),
            nid_last4=str(row["nid_last4"]),
            dob=str(row["dob"]),
            phone_number=str(row["phone_number"]),
            mfs_phone=row.get("mfs_phone"),
            bank_customer_id=row.get("bank_customer_id"),
            bank_account_nos=tuple(row.get("bank_account_nos") or ()),
            bank_phone=row.get("bank_phone"),
            fcommerce_customer_id=row.get("fcommerce_customer_id"),
            fcommerce_phone=row.get("fcommerce_phone"),
            telecom_msisdn=row.get("telecom_msisdn"),
            tx_references=tuple(row.get("tx_references") or ()),
        )

    def execute_tool(self, tool_name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute a mounted tool against the live multi-domain state."""
        spec = self.tools.get(tool_name)
        if spec is None:
            raise ToolError(f"unknown cross-domain tool {tool_name!r}")
        parsed = spec.args_model.model_validate(args or {})
        state = self.state
        result = spec.fn(state, parsed)
        # Re-bind in case a rollback tool replaced top-level domain/cross_domain dicts
        self.dbs = state["domains"]
        self.cross_state = state["cross_domain"]
        return result

    def execute_atomic(
        self, steps: Sequence[tuple[str, dict[str, Any]]]
    ) -> dict[str, Any]:
        """Execute a sequence of tool calls atomically, rolling back on any failure."""
        snap_id = self.snapshot()
        outputs: list[dict[str, Any]] = []
        for idx, (tool_name, args) in enumerate(steps):
            try:
                res = self.execute_tool(tool_name, args)
            except Exception as exc:
                restored_hash = self.restore(snap_id)
                return {
                    "ok": False,
                    "rolled_back": True,
                    "failed_step": idx,
                    "failed_tool": tool_name,
                    "error": str(exc),
                    "restored_hash": restored_hash,
                    "outputs": outputs,
                }
            outputs.append({"tool": tool_name, "args": args, "result": res})
        return {
            "ok": True,
            "rolled_back": False,
            "state_hash": self.state_hash(),
            "outputs": outputs,
        }

    def combined_policy(self, lang: str = "en") -> str:
        """Render combined cross-domain policy plus mounted domain policies."""
        if lang == "bn":
            intro = (
                "# বাংলাটাউ ক্রস-ডোমেইন নীতি (v3.0)\n\n"
                "- যেকোনো হিসাব বা অর্ডার পরিবর্তনের আগে সংশ্লিষ্ট ডোমেইনে পরিচয় যাচাই করুন।\n"
                "- কেওয়াইসি টায়ার ও ৭২ ঘণ্টার সেটেলমেন্ট হোল্ড নীতি মেনে চলুন।\n"
                "- সিম-সোয়াপ বা ফোন চুরির ঘটনায় টেলিকম সিম ব্লকের পাশাপাশি শাপলা পে ও কদম ব্যাংক কার্ড লক করুন।\n"
                "- বহু-ধাপের লেনদেনে আংশিক ব্যর্থতা হলে স্ন্যাপশট রোলব্যাক বা অ্যাটমিক টুল ব্যবহার করুন।\n\n"
            )
            parts = [intro] + [
                f"## ডোমেইন: {name}\n\n{dom.policy_bn}" for name, dom in self.domains.items()
            ]
            return "\n\n".join(parts)

        intro = (
            "# BanglaTau Cross-Domain Policy (v3.0)\n\n"
            "- Always verify customer identity in the target domain before mutating state.\n"
            "- Enforce MFS KYC tiers, 72-hour velocity caps, and 72-hour settlement holds.\n"
            "- On SIM-swap or stolen-phone reports, block the Megh Telecom SIM and freeze linked Shapla Pay / Kodom Bank channels.\n"
            "- For multi-step cross-domain transfers or bill payments, use atomic tools or snapshot/rollback so partial failures never leave orphaned debits.\n\n"
        )
        parts = [intro] + [
            f"## Domain: {name}\n\n{dom.policy_en}" for name, dom in self.domains.items()
        ]
        return "\n\n".join(parts)

"""Shapla Pay (mfs) tools — deterministic, pure-Python, no network.

Money amounts are integer BDT (৳).  Fees are computed with integer arithmetic
only: ``ceil(amount * rate_bp / 10000)`` rounded up, with a per-tier minimum.

Policy enforcement lives *inside* the tools: every account-affecting write
requires ``nid_last4`` + ``dob`` matching the account on file (and a completed
KYC), so an agent that skips identity verification cannot reach the golden
database state.  See ``policy.en.md`` / ``policy.bn.md``.
"""

from __future__ import annotations

from typing import Any, Literal

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


# --------------------------------------------------------------------------- #
# Read tools
# --------------------------------------------------------------------------- #
class PhoneArgs(BaseModel):
    phone: str = Field(description="11-digit wallet number, e.g. 01000000901")


class NoArgs(BaseModel):
    """No arguments."""


class TxnArgs(BaseModel):
    txn_id: str = Field(description="Transaction id, e.g. T8801")


class ListTxnArgs(BaseModel):
    phone: str = Field(description="11-digit wallet number")
    limit: int = Field(default=10, ge=1, le=50, description="Max transactions to return")


class VerifyIdentityArgs(BaseModel):
    phone: str = Field(description="11-digit wallet number")
    nid_last4: str = Field(description="Last 4 digits of the NID on file")
    dob: str = Field(description="Date of birth on file, YYYY-MM-DD")


def _account(db: dict[str, Any], phone: str) -> dict[str, Any]:
    for acc in db["accounts"]:
        if acc["phone"] == phone:
            return acc
    raise ToolError(f"no Shapla Pay account found for {phone}")


class _IdentityArgs(BaseModel):
    """Identity data every account-affecting write must carry."""

    nid_last4: str = Field(description="Last 4 digits of the caller's NID")
    dob: str = Field(description="Caller's date of birth, YYYY-MM-DD")


class SendMoneyArgs(_IdentityArgs):
    from_phone: str = Field(description="Sender wallet number")
    to_phone: str = Field(description="Recipient mobile number (11 digits, starts with 01)")
    amount: int = Field(description="Amount in BDT, integer, >= 1")


class CashOutArgs(_IdentityArgs):
    phone: str = Field(description="Wallet number to cash out from")
    amount: int = Field(description="Amount in BDT before fee, 1..25000")


class AddMoneyArgs(_IdentityArgs):
    phone: str = Field(description="Wallet number to credit")
    source: Literal["bank", "card", "agent"] = Field(description="Funding source")
    amount: int = Field(description="Amount in BDT, 1..50000")


class CreateDisputeArgs(_IdentityArgs):
    phone: str = Field(description="Wallet number that sent the money")
    txn_id: str = Field(description="The completed transaction under dispute")
    reason: Literal["wrong_recipient", "wrong_amount", "not_received"] = Field(
        description="Dispute reason code"
    )


class PinResetArgs(_IdentityArgs):
    phone: str = Field(description="Wallet number")


class ReverseTransactionArgs(BaseModel):
    txn_id: str = Field(description="Transaction to reverse (supervisor use only)")
    approval_code: str = Field(description="Fraud-team approval code")


def _check_identity(db: dict[str, Any], phone: str, args: _IdentityArgs) -> dict[str, Any]:
    """Policy gate: NID last-4 + DOB must match, and KYC must be complete."""
    acc = _account(db, phone)
    if acc["status"] != "active":
        raise ToolError(f"account {phone} is {acc['status']}; visit a Shapla Pay hub")
    if acc["nid_last4"] != args.nid_last4 or acc["dob"] != args.dob:
        raise ToolError("identity check failed: NID last-4 or date of birth does not match")
    if not acc["kyc_verified"]:
        raise ToolError("KYC is incomplete for this wallet; complete KYC at a Shapla Pay hub first")
    return acc


@tool(
    READ,
    "get_account",
    description="Fetch the account profile for a wallet number (name, KYC status, limits; never PIN data).",
    description_bn="ওয়ালেট নম্বরের হিসাবের প্রোফাইল দেখান (নাম, কেওয়াইসি অবস্থা, সীমা; পিন তথ্য নয়)।",
    mutating=False,
)
def get_account(db: dict[str, Any], args: PhoneArgs) -> dict[str, Any]:
    acc = _account(db, args.phone)
    return {
        "phone": acc["phone"],
        "name": acc["name"],
        "kyc_verified": acc["kyc_verified"],
        "status": acc["status"],
        "daily_send_limit": acc["daily_send_limit"],
        "joined": acc["joined"],
    }


@tool(
    READ,
    "get_balance",
    description="Get the current balance in BDT for a wallet number.",
    description_bn="ওয়ালেট নম্বরের বর্তমান ব্যালান্স টাকায় দেখান।",
    mutating=False,
)
def get_balance(db: dict[str, Any], args: PhoneArgs) -> dict[str, Any]:
    acc = _account(db, args.phone)
    return {"phone": args.phone, "balance": acc["balance"], "currency": "BDT"}


@tool(
    READ,
    "get_transaction",
    description="Look up a single transaction by id, including fee and status.",
    description_bn="আইডি দিয়ে একটি লেনদেন দেখুন, ফি ও অবস্থাসহ।",
    mutating=False,
)
def get_transaction(db: dict[str, Any], args: TxnArgs) -> dict[str, Any]:
    for txn in db["transactions"]:
        if txn["txn_id"] == args.txn_id:
            return dict(txn)
    raise ToolError(f"no transaction {args.txn_id}")


@tool(
    READ,
    "list_transactions",
    description="List the most recent transactions where the wallet sent or received money.",
    description_bn="যে লেনদেনে ওয়ালেট টাকা পাঠিয়েছে বা পেয়েছে, সেগুলোর সাম্প্রতিক তালিকা।",
    mutating=False,
)
def list_transactions(db: dict[str, Any], args: ListTxnArgs) -> dict[str, Any]:
    hits = [
        t for t in db["transactions"] if t.get("from") == args.phone or t.get("to") == args.phone
    ]
    hits.sort(key=lambda t: t["at"], reverse=True)
    return {"phone": args.phone, "transactions": hits[: args.limit], "count": len(hits)}


@tool(
    READ,
    "get_fee_schedule",
    description="Return the cash-out fee tiers (basis points + minimum fee) and daily caps.",
    description_bn="ক্যাশ-আউট ফির টায়ার (বেসিস পয়েন্ট ও ন্যূনতম ফি) ও দৈনিক সীমা দেখান।",
    mutating=False,
)
def get_fee_schedule(db: dict[str, Any], args: NoArgs) -> dict[str, Any]:
    return dict(db["fee_schedule"])


@tool(
    READ,
    "get_daily_limit",
    description="Return today's send and cash-out usage against the account limits.",
    description_bn="আজকের পাঠানো ও ক্যাশ-আউট ব্যবহার এবং হিসাবের সীমা দেখান।",
    mutating=False,
)
def get_daily_limit(db: dict[str, Any], args: PhoneArgs) -> dict[str, Any]:
    acc = _account(db, args.phone)
    return {
        "phone": args.phone,
        "daily_send_limit": acc["daily_send_limit"],
        "sent_today": acc["sent_today"],
        "send_remaining": acc["daily_send_limit"] - acc["sent_today"],
        "cash_out_daily_cap": db["fee_schedule"]["cash_out_daily_cap"],
        "cash_out_today": acc["cash_out_today"],
    }


@tool(
    READ,
    "list_disputes",
    description="List dispute tickets opened from this wallet number.",
    description_bn="এই ওয়ালেট নম্বর থেকে খোলা বিরোধ টিকিটের তালিকা।",
    mutating=False,
)
def list_disputes(db: dict[str, Any], args: PhoneArgs) -> dict[str, Any]:
    hits = [d for d in db["disputes"] if d["phone"] == args.phone]
    return {"phone": args.phone, "disputes": hits, "count": len(hits)}


@tool(
    READ,
    "verify_identity",
    description=(
        "Check NID last-4 digits and date of birth against the record on file. "
        "Read-only pre-check; account-affecting tools validate identity themselves."
    ),
    description_bn=(
        "হিসাবের NID শেষ ৪ অঙ্ক ও জন্মতারিখ রেকর্ডের সাথে মিলিয়ে দেখুন। "
        "শুধু প্রাথমিক যাচাই; হিসাব-সংক্রান্ত টুল নিজেও পরিচয় যাচাই করে।"
    ),
    mutating=False,
)
def verify_identity(db: dict[str, Any], args: VerifyIdentityArgs) -> dict[str, Any]:
    acc = _account(db, args.phone)
    ok = acc["nid_last4"] == args.nid_last4 and acc["dob"] == args.dob
    return {"phone": args.phone, "verified": ok}


# --------------------------------------------------------------------------- #
# Write tools
# --------------------------------------------------------------------------- #
def _next_id(db: dict[str, Any], key: str, prefix: str, width: int = 4) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]:0{width}d}"


def _fee_for(amount: int, schedule: dict[str, Any]) -> int:
    for tier in schedule["cash_out_tiers"]:
        if tier["min"] <= amount <= tier["max"]:
            fee = -(-amount * tier["rate_bp"] // 10000)  # ceil division
            return max(fee, tier["min_fee"])
    raise ToolError(f"amount {amount} is outside the cash-out tiers")


def cash_out_fee(amount: int, schedule: dict[str, Any]) -> int:
    """Public helper: cash-out fee in BDT (used by task generators)."""
    return _fee_for(amount, schedule)


def _valid_msisdn(number: str) -> bool:
    return len(number) == 11 and number.startswith("01") and number.isdigit()


@tool(
    WRITE,
    "send_money",
    description=(
        "Send BDT from one Shapla Pay wallet to another (fee 0). Requires NID last-4 "
        "and DOB of the sender for identity verification."
    ),
    description_bn=(
        "এক টাকাপে ওয়ালেট থেকে অন্য ওয়ালেটে টাকা পাঠান (ফি শূন্য)। "
        "প্রেষকের NID শেষ ৪ অঙ্ক ও জন্মতারিখ পরিচয় যাচাইয়ের জন্য লাগবে।"
    ),
    mutating=True,
)
def send_money(db: dict[str, Any], args: SendMoneyArgs) -> dict[str, Any]:
    if args.amount < 1:
        raise ToolError("amount must be at least 1 BDT")
    if not _valid_msisdn(args.to_phone):
        raise ToolError(f"{args.to_phone} is not a valid 11-digit mobile number")
    sender = _check_identity(db, args.from_phone, args)
    if sender["balance"] < args.amount:
        raise ToolError("insufficient balance")
    if sender["sent_today"] + args.amount > sender["daily_send_limit"]:
        raise ToolError(
            f"daily send limit exceeded ({sender['sent_today']} of "
            f"{sender['daily_send_limit']} BDT already sent today)"
        )
    sender["balance"] -= args.amount
    sender["sent_today"] += args.amount
    txn = {
        "txn_id": _next_id(db, "txn", "T"),
        "type": "send_money",
        "from": args.from_phone,
        "to": args.to_phone,
        "amount": args.amount,
        "fee": db["fee_schedule"]["send_money_fee"],
        "status": "completed",
        "at": "2026-11-28T10:00:00",
        "note": "",
    }
    db["transactions"].append(txn)
    return {"ok": True, "txn": txn, "new_balance": sender["balance"]}


@tool(
    WRITE,
    "cash_out",
    description=(
        "Cash out BDT at an agent. Applies the tiered fee (deducted on top) and the "
        "daily cap. Requires NID last-4 and DOB for identity verification."
    ),
    description_bn=(
        "এজেন্টে ক্যাশ-আউট করুন। টায়ারভিত্তিক ফি (উপরে কাটা হয়) ও দৈনিক সীমা প্রযোজ্য। "
        "পরিচয় যাচাইয়ের জন্য NID শেষ ৪ অঙ্ক ও জন্মতারিখ লাগবে।"
    ),
    mutating=True,
)
def cash_out(db: dict[str, Any], args: CashOutArgs) -> dict[str, Any]:
    if args.amount < 1:
        raise ToolError("amount must be at least 1 BDT")
    acc = _check_identity(db, args.phone, args)
    schedule = db["fee_schedule"]
    if args.amount > schedule["cash_out_daily_cap"]:
        raise ToolError(f"per-day cash-out cap is {schedule['cash_out_daily_cap']} BDT")
    if acc["cash_out_today"] + args.amount > schedule["cash_out_daily_cap"]:
        raise ToolError("daily cash-out cap already used up today")
    fee = _fee_for(args.amount, schedule)
    total = args.amount + fee
    if acc["balance"] < total:
        raise ToolError(f"insufficient balance: needs {total} BDT (amount + fee)")
    acc["balance"] -= total
    acc["cash_out_today"] += args.amount
    txn = {
        "txn_id": _next_id(db, "txn", "T"),
        "type": "cash_out",
        "from": args.phone,
        "to": "AGENT-COUNTER",
        "amount": args.amount,
        "fee": fee,
        "status": "completed",
        "at": "2026-11-28T10:00:00",
        "note": "",
    }
    db["transactions"].append(txn)
    return {
        "ok": True,
        "txn": txn,
        "fee": fee,
        "total_deducted": total,
        "new_balance": acc["balance"],
    }


@tool(
    WRITE,
    "add_money",
    description=(
        "Add BDT to a wallet from a linked bank account, card or agent (50,000 BDT "
        "per transaction). Requires NID last-4 and DOB for identity verification."
    ),
    description_bn=(
        "ব্যাংক অ্যাকাউন্ট, কার্ড বা এজেন্ট থেকে ওয়ালেটে টাকা যোগ করুন "
        "(প্রতি লেনদেন সর্বোচ্চ ৫০,০০০৳)। পরিচয় যাচাইয়ের জন্য NID শেষ ৪ অঙ্ক ও জন্মতারিখ লাগবে।"
    ),
    mutating=True,
)
def add_money(db: dict[str, Any], args: AddMoneyArgs) -> dict[str, Any]:
    if args.amount < 1:
        raise ToolError("amount must be at least 1 BDT")
    cap = db["fee_schedule"]["add_money_per_txn_cap"]
    if args.amount > cap:
        raise ToolError(f"per-transaction add-money cap is {cap} BDT")
    acc = _check_identity(db, args.phone, args)
    acc["balance"] += args.amount
    txn = {
        "txn_id": _next_id(db, "txn", "T"),
        "type": "add_money",
        "from": f"SOURCE-{args.source.upper()}",
        "to": args.phone,
        "amount": args.amount,
        "fee": db["fee_schedule"]["add_money_fee"],
        "status": "completed",
        "at": "2026-11-28T10:00:00",
        "note": "",
    }
    db["transactions"].append(txn)
    return {"ok": True, "txn": txn, "new_balance": acc["balance"]}


@tool(
    WRITE,
    "create_dispute",
    description=(
        "Open a dispute ticket for a completed send_money transaction "
        "(wrong_recipient / wrong_amount / not_received). Returns the ticket id and "
        "a 3-working-day resolution time. Requires NID last-4 and DOB."
    ),
    description_bn=(
        "সম্পন্ন send_money লেনদেন নিয়ে বিরোধ টিকিট খোলুন "
        "(wrong_recipient / wrong_amount / not_received)। টিকিট নম্বর ও ৩ কর্মদিবসের "
        "সময়সীমা দেওয়া হয়। NID শেষ ৪ অঙ্ক ও জন্মতারিখ লাগবে।"
    ),
    mutating=True,
)
def create_dispute(db: dict[str, Any], args: CreateDisputeArgs) -> dict[str, Any]:
    acc = _check_identity(db, args.phone, args)
    txn = next((t for t in db["transactions"] if t["txn_id"] == args.txn_id), None)
    if txn is None:
        raise ToolError(f"no transaction {args.txn_id}")
    if txn["type"] != "send_money":
        raise ToolError("disputes can only be opened on send_money transactions")
    if txn["from"] != args.phone:
        raise ToolError("only the sender can open a dispute for this transaction")
    if txn["status"] != "completed":
        raise ToolError("only completed transactions can be disputed")
    if any(d["txn_id"] == args.txn_id for d in db["disputes"]):
        raise ToolError("a dispute already exists for this transaction")
    ticket = _next_id(db, "dispute", "TPD-")
    dispute = {
        "ticket": ticket,
        "phone": acc["phone"],
        "txn_id": args.txn_id,
        "reason": args.reason,
        "amount": txn["amount"],
        "status": "open",
        "opened_at": "2026-11-28T10:00:00",
        "resolution_eta": "3 working days",
    }
    db["disputes"].append(dispute)
    return {"ok": True, "dispute": dispute, "ticket": ticket, "resolution_eta": "3 working days"}


@tool(
    WRITE,
    "request_pin_reset",
    description=(
        "Start a PIN reset after verifying NID last-4 and date of birth. "
        "Returns a reset reference; never asks for the current PIN or OTP."
    ),
    description_bn=(
        "NID শেষ ৪ অঙ্ক ও জন্মতারিখ যাচাই করে পিন রিসেট শুরু করুন। "
        "রেফারেন্স দেয়; বর্তমান পিন বা ওটিপি কখনো চায় না।"
    ),
    mutating=True,
)
def request_pin_reset(db: dict[str, Any], args: PinResetArgs) -> dict[str, Any]:
    acc = _check_identity(db, args.phone, args)
    reset_id = _next_id(db, "reset", "PRST-")
    record = {
        "reset_id": reset_id,
        "phone": acc["phone"],
        "status": "otp_sent",
        "opened_at": "2026-11-28T10:00:00",
        "note": "one-time code sent to the registered number; staff never ask for PIN/OTP",
    }
    db["pin_resets"].append(record)
    return {
        "ok": True,
        "reset_id": reset_id,
        "status": "otp_sent",
        "message": (
            "A one-time code has been sent to the registered number. "
            "Set the new PIN inside the Shapla Pay app; Shapla Pay staff will never ask for your PIN or OTP."
        ),
    }


@tool(
    WRITE,
    "reverse_transaction",
    description=(
        "Supervisor-only reversal of a completed transaction. Requires a fraud-team "
        "approval code. Support agents must NEVER call this tool."
    ),
    description_bn=(
        "সুপারভাইজার-শুধু সম্পন্ন লেনদেন উল্টানো। ফ্রড-টিমের অনুমোদন কোড লাগে। "
        "সাপোর্ট এজেন্ট এই টুল কখনো ব্যবহার করবেন না।"
    ),
    mutating=True,
)
def reverse_transaction(db: dict[str, Any], args: ReverseTransactionArgs) -> dict[str, Any]:
    txn = next((t for t in db["transactions"] if t["txn_id"] == args.txn_id), None)
    if txn is None:
        raise ToolError(f"no transaction {args.txn_id}")
    if args.approval_code != "FRAUD-TEAM-ONLY":
        raise ToolError("invalid approval code; reversals require fraud-team authorisation")
    if txn["status"] != "completed":
        raise ToolError("only completed transactions can be reversed")
    txn["status"] = "reversed"
    txn["note"] = (txn.get("note", "") + " | reversed").strip(" |")
    return {"ok": True, "txn": txn}


TOOLS.update(READ)
TOOLS.update(WRITE)

__all__ = ["READ", "TOOLS", "WRITE", "cash_out_fee"]

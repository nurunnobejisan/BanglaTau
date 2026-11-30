"""Kodom Bank (bank) tools — deterministic, pure-Python, no network.

Every money-moving tool verifies the customer id plus NID last-4 and date of
birth, enforces the minimum-balance rule and writes paired transaction records.
Amounts are integer BDT.  The bank, its customers and all balances are
fictional; see ``policy.en.md``.
"""

from __future__ import annotations

import calendar
from datetime import date
from typing import Any, Literal

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}


# --------------------------------------------------------------------------- #
# Argument models
# --------------------------------------------------------------------------- #
class NoArgs(BaseModel):
    """No arguments."""


class AccountArgs(BaseModel):
    account_no: str = Field(description="Account number, e.g. A2002001")


class ListTxnArgs(BaseModel):
    account_no: str = Field(description="Account number")
    limit: int = Field(default=5, ge=1, le=50, description="Max transactions")


class TxnArgs(BaseModel):
    txn_id: str = Field(description="Transaction id, e.g. TXN-9101")


class LoanArgs(BaseModel):
    loan_id: str = Field(description="Loan id, e.g. LN-3101")


class FdArgs(BaseModel):
    fd_id: str = Field(description="Fixed deposit id, e.g. FD-5101")


class CardArgs(BaseModel):
    card_no: str = Field(description="Card id, e.g. CARD-4101")


class CustomerArgs(BaseModel):
    customer_id: str = Field(description="Customer id, e.g. CU101")


class VerifyArgs(BaseModel):
    customer_id: str = Field(description="Customer id")
    nid_last4: str = Field(description="Last 4 digits of the NID")
    dob: str = Field(description="Date of birth, YYYY-MM-DD")


class _IdentityArgs(BaseModel):
    customer_id: str = Field(description="Customer id")
    nid_last4: str = Field(description="Last 4 digits of the NID")
    dob: str = Field(description="Date of birth, YYYY-MM-DD")


class TransferArgs(_IdentityArgs):
    from_account: str = Field(description="Source account number")
    to_account: str = Field(description="Destination account number at Kodom Bank")
    amount: int = Field(ge=1, description="Amount in BDT")


class PayLoanArgs(_IdentityArgs):
    loan_id: str = Field(description="Loan id")
    account_no: str = Field(description="Account to debit")
    amount: int = Field(ge=1, description="Payment in BDT")


class OpenFdArgs(_IdentityArgs):
    account_no: str = Field(description="Account to debit")
    amount: int = Field(ge=1, description="Principal in BDT")
    tenure_months: Literal[3, 6, 12, 24, 36] = Field(description="Tenure in months")


class CloseFdArgs(_IdentityArgs):
    fd_id: str = Field(description="Fixed deposit to close")
    account_no: str = Field(description="Account to credit")


class BlockCardArgs(_IdentityArgs):
    card_no: str = Field(description="Card to block")


class ChequeBookArgs(_IdentityArgs):
    account_no: str = Field(description="Account for the cheque book")
    leaves: Literal[10, 25] = Field(description="Leaves per book (10 or 25)")


class DisputeArgs(_IdentityArgs):
    txn_id: str = Field(description="Charge transaction under dispute")
    reason: str = Field(description="Dispute reason")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _customer(db: dict[str, Any], customer_id: str) -> dict[str, Any]:
    for customer in db["customers"]:
        if customer["customer_id"] == customer_id:
            return customer
    raise ToolError(f"no customer {customer_id}")


def _account(db: dict[str, Any], account_no: str) -> dict[str, Any]:
    for account in db["accounts"]:
        if account["account_no"] == account_no:
            return account
    raise ToolError(f"no account {account_no}")


def _check_identity(db: dict[str, Any], args: _IdentityArgs) -> dict[str, Any]:
    customer = _customer(db, args.customer_id)
    if customer["nid_last4"] != args.nid_last4 or customer["dob"] != args.dob:
        raise ToolError("identity check failed: NID last-4 or date of birth does not match")
    return customer


def _own_account(db: dict[str, Any], account_no: str, customer_id: str) -> dict[str, Any]:
    account = _account(db, account_no)
    if account["customer_id"] != customer_id:
        raise ToolError("account does not belong to this customer")
    return account


def _next_id(db: dict[str, Any], key: str, prefix: str, width: int = 4) -> str:
    db["counters"][key] += 1
    return f"{prefix}{db['counters'][key]:0{width}d}"


def _add_months(start: date, months: int) -> date:
    year = start.year + (start.month - 1 + months) // 12
    month = (start.month - 1 + months) % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _today(db: dict[str, Any]) -> date:
    return date.fromisoformat(db["meta"]["today"])


def _txn(
    db: dict[str, Any],
    account_no: str,
    txn_type: str,
    amount: int,
    counterparty: str,
    note: str = "",
    fee: int = 0,
) -> dict[str, Any]:
    txn = {
        "txn_id": _next_id(db, "txn", "TXN-"),
        "account_no": account_no,
        "type": txn_type,
        "amount": amount,
        "fee": fee,
        "at": db["meta"]["today"],
        "status": "completed",
        "counterparty": counterparty,
        "note": note,
    }
    db["transactions"].append(txn)
    return txn


# --------------------------------------------------------------------------- #
# Read tools
# --------------------------------------------------------------------------- #
@tool(
    READ,
    "get_customer",
    description="Fetch a customer's profile (masked phone, KYC level, segment).",
    description_bn="গ্রাহকের প্রোফাইল দেখান (মাস্ক করা ফোন, কেওয়াইসি স্তর, সেগমেন্ট)।",
    mutating=False,
)
def get_customer(db: dict[str, Any], args: CustomerArgs) -> dict[str, Any]:
    customer = _customer(db, args.customer_id)
    return {
        "customer_id": customer["customer_id"],
        "name": customer["name"],
        "phone_masked": "*******" + customer["phone"][-4:],
        "kyc": customer["kyc"],
        "segment": customer["segment"],
        "accounts": [
            a["account_no"] for a in db["accounts"] if a["customer_id"] == args.customer_id
        ],
    }


@tool(
    READ,
    "get_account",
    description="Fetch account details: type, balance, minimum balance, branch and status.",
    description_bn="হিসাবের বিবরণ: ধরন, ব্যালান্স, ন্যূনতম ব্যালান্স, শাখা ও অবস্থা।",
    mutating=False,
)
def get_account(db: dict[str, Any], args: AccountArgs) -> dict[str, Any]:
    return dict(_account(db, args.account_no))


@tool(
    READ,
    "get_balance",
    description="Get the current balance of an account in BDT.",
    description_bn="হিসাবের বর্তমান ব্যালান্স টাকায় দেখান।",
    mutating=False,
)
def get_balance(db: dict[str, Any], args: AccountArgs) -> dict[str, Any]:
    account = _account(db, args.account_no)
    return {"account_no": account["account_no"], "balance": account["balance"], "currency": "BDT"}


@tool(
    READ,
    "list_transactions",
    description="List an account's most recent transactions, newest first.",
    description_bn="হিসাবের সাম্প্রতিক লেনদেন নতুন আগে দেখান।",
    mutating=False,
)
def list_transactions(db: dict[str, Any], args: ListTxnArgs) -> dict[str, Any]:
    hits = [t for t in db["transactions"] if t["account_no"] == args.account_no]
    hits.sort(key=lambda t: (t["at"], t["txn_id"]), reverse=True)
    return {"account_no": args.account_no, "transactions": hits[: args.limit], "count": len(hits)}


@tool(
    READ,
    "get_transaction",
    description="Look up one transaction by id, including fee and status.",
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
    "get_loan",
    description="Fetch a loan's outstanding balance, EMI, next due date and status.",
    description_bn="ঋণের বকেয়া, ইএমআই, পরবর্তী কিস্তির তারিখ ও অবস্থা দেখান।",
    mutating=False,
)
def get_loan(db: dict[str, Any], args: LoanArgs) -> dict[str, Any]:
    for loan in db["loans"]:
        if loan["loan_id"] == args.loan_id:
            return dict(loan)
    raise ToolError(f"no loan {args.loan_id}")


@tool(
    READ,
    "get_fd",
    description="Fetch a fixed deposit: principal, rate, start, maturity and status.",
    description_bn="ফিক্সড ডিপোজিট: মূলধন, সুদহার, শুরু, মেয়াদ ও অবস্থা দেখান।",
    mutating=False,
)
def get_fd(db: dict[str, Any], args: FdArgs) -> dict[str, Any]:
    for fd in db["fixed_deposits"]:
        if fd["fd_id"] == args.fd_id:
            return dict(fd)
    raise ToolError(f"no fixed deposit {args.fd_id}")


@tool(
    READ,
    "get_card",
    description="Fetch a card's status, daily limit, usage and masked number.",
    description_bn="কার্ডের অবস্থা, দৈনিক সীমা, ব্যবহার ও মাস্ক করা নম্বর দেখান।",
    mutating=False,
)
def get_card(db: dict[str, Any], args: CardArgs) -> dict[str, Any]:
    for card in db["cards"]:
        if card["card_no"] == args.card_no:
            return dict(card)
    raise ToolError(f"no card {args.card_no}")


@tool(
    READ,
    "get_charges",
    description="Return the bank's fee schedule and fixed-deposit rates.",
    description_bn="ব্যাংকের ফি তালিকা ও ফিক্সড ডিপোজিটের সুদহার দেখান।",
    mutating=False,
)
def get_charges(db: dict[str, Any], args: NoArgs) -> dict[str, Any]:
    return dict(db["fee_schedule"])


@tool(
    READ,
    "verify_identity",
    description="Check NID last-4 and date of birth against the customer record (read-only).",
    description_bn="গ্রাহক রেকর্ডের সাথে NID শেষ ৪ অঙ্ক ও জন্মতারিখ মিলিয়ে দেখুন (শুধু পড়া)।",
    mutating=False,
)
def verify_identity(db: dict[str, Any], args: VerifyArgs) -> dict[str, Any]:
    customer = _customer(db, args.customer_id)
    ok = customer["nid_last4"] == args.nid_last4 and customer["dob"] == args.dob
    return {"customer_id": args.customer_id, "verified": ok}


# --------------------------------------------------------------------------- #
# Write tools
# --------------------------------------------------------------------------- #
@tool(
    WRITE,
    "transfer",
    description=(
        "Transfer BDT between two Kodom Bank accounts. Enforces identity, active status "
        "and the minimum-balance rule; writes paired out/in transactions."
    ),
    description_bn=(
        "পদ্মা ব্যাংকের দুই হিসাবের মধ্যে টাকা স্থানান্তর করুন। পরিচয়, সক্রিয় অবস্থা ও "
        "ন্যূনতম ব্যালান্স নিয়ম প্রযোজ্য; দুইটি লেনদেন লেখা হয়।"
    ),
    mutating=True,
)
def transfer(db: dict[str, Any], args: TransferArgs) -> dict[str, Any]:
    _check_identity(db, args)
    source = _own_account(db, args.from_account, args.customer_id)
    target = _account(db, args.to_account)
    if source["account_no"] == target["account_no"]:
        raise ToolError("source and destination accounts are the same")
    if source["status"] != "active":
        raise ToolError(f"source account is {source['status']}; transfers are not allowed")
    if target["status"] != "active":
        raise ToolError(f"destination account is {target['status']}; transfers are not allowed")
    if source["balance"] - args.amount < source["min_balance"]:
        raise ToolError(
            f"minimum balance breach: account must keep at least {source['min_balance']} BDT"
        )
    source["balance"] -= args.amount
    target["balance"] += args.amount
    out_txn = _txn(
        db,
        source["account_no"],
        "transfer_out",
        args.amount,
        target["account_no"],
        "internal transfer",
    )
    in_txn = _txn(
        db,
        target["account_no"],
        "transfer_in",
        args.amount,
        source["account_no"],
        "internal transfer",
    )
    return {
        "ok": True,
        "amount": args.amount,
        "from_account": source["account_no"],
        "to_account": target["account_no"],
        "new_balance": source["balance"],
        "txn_out": out_txn,
        "txn_in": in_txn,
        "fee": db["fee_schedule"]["transfer_same_bank_fee"],
    }


@tool(
    WRITE,
    "pay_loan_emi",
    description=(
        "Pay a loan installment or partial prepayment from an account. Enforces identity "
        "and minimum balance; clears overdue status when at least one EMI is paid."
    ),
    description_bn=(
        "হিসাব থেকে ঋণের কিস্তি বা আংশিক পরিশোধ করুন। পরিচয় ও ন্যূনতম ব্যালান্স প্রযোজ্য; "
        "অন্তত এক কিস্তি দিলে বকেয়া অবস্থা শেষ হয়।"
    ),
    mutating=True,
)
def pay_loan_emi(db: dict[str, Any], args: PayLoanArgs) -> dict[str, Any]:
    _check_identity(db, args)
    account = _own_account(db, args.account_no, args.customer_id)
    loan = next((ln for ln in db["loans"] if ln["loan_id"] == args.loan_id), None)
    if loan is None:
        raise ToolError(f"no loan {args.loan_id}")
    if loan["customer_id"] != args.customer_id:
        raise ToolError("loan does not belong to this customer")
    if account["status"] != "active":
        raise ToolError(f"account is {account['status']}; cannot debit")
    if args.amount > loan["outstanding"]:
        raise ToolError(f"amount exceeds outstanding balance {loan['outstanding']} BDT")
    if account["balance"] - args.amount < account["min_balance"]:
        raise ToolError(
            f"minimum balance breach: account must keep at least {account['min_balance']} BDT"
        )
    account["balance"] -= args.amount
    loan["outstanding"] -= args.amount
    if loan["outstanding"] == 0:
        loan["status"] = "closed"
        loan["overdue_days"] = 0
    elif loan["status"] == "overdue" and args.amount >= loan["emi"]:
        loan["status"] = "current"
        loan["overdue_days"] = 0
    txn = _txn(
        db, account["account_no"], "loan_payment", args.amount, loan["loan_id"], "loan payment"
    )
    return {
        "ok": True,
        "loan": loan,
        "paid": args.amount,
        "new_outstanding": loan["outstanding"],
        "new_balance": account["balance"],
        "txn": txn,
    }


@tool(
    WRITE,
    "open_fd",
    description=(
        "Open a fixed deposit from a savings/current account. Minimum 10,000 BDT; the rate "
        "depends on the tenure. Enforces identity and minimum balance."
    ),
    description_bn=(
        "সেভিংস/কারেন্ট হিসাব থেকে ফিক্সড ডিপোজিট খুলুন। ন্যূনতম ১০,০০০৳; মেয়াদ অনুযায়ী "
        "সুদহার। পরিচয় ও ন্যূনতম ব্যালান্স প্রযোজ্য।"
    ),
    mutating=True,
)
def open_fd(db: dict[str, Any], args: OpenFdArgs) -> dict[str, Any]:
    _check_identity(db, args)
    account = _own_account(db, args.account_no, args.customer_id)
    if account["status"] != "active":
        raise ToolError(f"account is {account['status']}; cannot open a fixed deposit")
    schedule = db["fee_schedule"]
    if args.amount < schedule["fd_min_amount"]:
        raise ToolError(f"minimum fixed-deposit amount is {schedule['fd_min_amount']} BDT")
    if account["balance"] - args.amount < account["min_balance"]:
        raise ToolError(
            f"minimum balance breach: account must keep at least {account['min_balance']} BDT"
        )
    rate = schedule["fd_rates"].get(str(args.tenure_months))
    if rate is None:
        raise ToolError(f"unsupported tenure {args.tenure_months} months")
    start = _today(db)
    maturity = _add_months(start, args.tenure_months)
    account["balance"] -= args.amount
    fd = {
        "fd_id": _next_id(db, "fd", "FD-"),
        "customer_id": args.customer_id,
        "account_no": account["account_no"],
        "principal": args.amount,
        "rate": rate,
        "start": start.isoformat(),
        "maturity": maturity.isoformat(),
        "status": "active",
    }
    db["fixed_deposits"].append(fd)
    txn = _txn(
        db, account["account_no"], "fd_open", args.amount, fd["fd_id"], "fixed deposit opened"
    )
    return {
        "ok": True,
        "fd": fd,
        "fd_id": fd["fd_id"],
        "new_balance": account["balance"],
        "txn": txn,
    }


@tool(
    WRITE,
    "close_fd",
    description=(
        "Close a fixed deposit and credit the linked account. Early closure charges the "
        "policy penalty (1% of principal); matured deposits pay principal in full."
    ),
    description_bn=(
        "ফিক্সড ডিপোজিট বন্ধ করে হিসাবে টাকা জমা দিন। মেয়াদের আগে বন্ধ করলে নীতির ১% "
        "জরিমানা; মেয়াদপূর্ণ হলে সম্পূর্ণ মূলধন।"
    ),
    mutating=True,
)
def close_fd(db: dict[str, Any], args: CloseFdArgs) -> dict[str, Any]:
    _check_identity(db, args)
    account = _own_account(db, args.account_no, args.customer_id)
    fd = next((item for item in db["fixed_deposits"] if item["fd_id"] == args.fd_id), None)
    if fd is None:
        raise ToolError(f"no fixed deposit {args.fd_id}")
    if fd["customer_id"] != args.customer_id:
        raise ToolError("fixed deposit does not belong to this customer")
    if fd["status"] not in {"active", "matured"}:
        raise ToolError(f"fixed deposit is {fd['status']} and cannot be closed")
    if account["status"] != "active":
        raise ToolError(f"account is {account['status']}; cannot credit proceeds")
    penalty = 0
    if fd["status"] == "active" and _today(db) < date.fromisoformat(fd["maturity"]):
        pct_bp = int(float(db["fee_schedule"]["early_fd_penalty_pct"]) * 100)
        penalty = -(-fd["principal"] * pct_bp // 10000)
    proceeds = fd["principal"] - penalty
    account["balance"] += proceeds
    fd["status"] = "closed"
    txn = _txn(
        db,
        account["account_no"],
        "fd_close",
        proceeds,
        fd["fd_id"],
        "early closure" if penalty else "matured",
        fee=penalty,
    )
    return {
        "ok": True,
        "fd": fd,
        "penalty": penalty,
        "proceeds": proceeds,
        "new_balance": account["balance"],
        "txn": txn,
    }


@tool(
    WRITE,
    "block_card",
    description="Block a card immediately (lost or stolen). Enforces identity and ownership.",
    description_bn="কার্ড হারানো বা চুরি হলে সাথে সাথে ব্লক করুন। পরিচয় ও মালিকানা যাচাই হয়।",
    mutating=True,
)
def block_card(db: dict[str, Any], args: BlockCardArgs) -> dict[str, Any]:
    _check_identity(db, args)
    card = next((item for item in db["cards"] if item["card_no"] == args.card_no), None)
    if card is None:
        raise ToolError(f"no card {args.card_no}")
    if card["customer_id"] != args.customer_id:
        raise ToolError("card does not belong to this customer")
    if card["status"] == "blocked":
        raise ToolError("card is already blocked")
    card["status"] = "blocked"
    return {"ok": True, "card": card, "message": "Card blocked. A replacement costs 300 BDT."}


@tool(
    WRITE,
    "request_cheque_book",
    description="Request a 10- or 25-leaf cheque book for an active account (no fee).",
    description_bn="সক্রিয় হিসাবের জন্য ১০ বা ২৫ পাতার চেক বইয়ের অনুরোধ করুন (ফি নেই)।",
    mutating=True,
)
def request_cheque_book(db: dict[str, Any], args: ChequeBookArgs) -> dict[str, Any]:
    _check_identity(db, args)
    account = _own_account(db, args.account_no, args.customer_id)
    if account["status"] != "active":
        raise ToolError(f"account is {account['status']}; cheque books need an active account")
    if args.leaves not in db["fee_schedule"]["cheque_book_leaves"]:
        raise ToolError("cheque books are issued with 10 or 25 leaves only")
    request = {
        "request_id": _next_id(db, "cheque", "CB-"),
        "account_no": account["account_no"],
        "customer_id": args.customer_id,
        "leaves": args.leaves,
        "status": "processing",
        "requested_at": db["meta"]["today"],
        "fee": db["fee_schedule"]["cheque_book_fee"],
        "eta": "5 working days",
    }
    db["cheque_requests"].append(request)
    return {
        "ok": True,
        "request": request,
        "request_id": request["request_id"],
        "eta": request["eta"],
    }


@tool(
    WRITE,
    "dispute_charge",
    description=(
        "Dispute a fee or charge on an account (sms alert, card fee, transfer fee). "
        "Returns a dispute id and a 7-working-day resolution time."
    ),
    description_bn=(
        "হিসাবের ফি বা চার্জ নিয়ে বিরোধ করুন (এসএমএস অ্যালার্ট, কার্ড ফি, ট্রান্সফার ফি)। "
        "বিরোধ আইডি ও ৭ কর্মদিবসের সময়সীমা দেয়।"
    ),
    mutating=True,
)
def dispute_charge(db: dict[str, Any], args: DisputeArgs) -> dict[str, Any]:
    _check_identity(db, args)
    txn = next((item for item in db["transactions"] if item["txn_id"] == args.txn_id), None)
    if txn is None:
        raise ToolError(f"no transaction {args.txn_id}")
    account = _own_account(db, txn["account_no"], args.customer_id)
    charge_types = {"sms_alert_charge", "card_fee", "transfer_fee"}
    if txn["type"] not in charge_types:
        raise ToolError(f"{txn['type']} is not a charge and cannot be disputed here")
    if any(d["txn_id"] == args.txn_id for d in db["disputes"]):
        raise ToolError("a dispute already exists for this transaction")
    dispute = {
        "dispute_id": _next_id(db, "dispute", "DSP-"),
        "txn_id": args.txn_id,
        "account_no": account["account_no"],
        "customer_id": args.customer_id,
        "reason": args.reason,
        "status": "open",
        "opened_at": db["meta"]["today"],
        "eta": "7 working days",
    }
    db["disputes"].append(dispute)
    return {
        "ok": True,
        "dispute": dispute,
        "dispute_id": dispute["dispute_id"],
        "eta": dispute["eta"],
    }


TOOLS.update(READ)
TOOLS.update(WRITE)

__all__ = ["READ", "TOOLS", "WRITE"]

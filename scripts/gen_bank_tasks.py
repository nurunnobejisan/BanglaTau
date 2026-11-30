"""Generate domains/bank/tasks.jsonl (Kodom Bank PLC).

20 templates x 3 variants = 60 tasks.  Every draft is replayed against the real
tools to compute ``final_db_hash``; an unsolvable draft fails the generator.

Run:  python scripts/gen_bank_tasks.py
"""

from __future__ import annotations

from typing import Any

from banglatau.domains import load_domain

from taskgen import Draft, generate

DOM = load_domain("bank")
DB = DOM.db
CUSTOMERS = {c["customer_id"]: c for c in DB["customers"]}
ACCOUNTS = {a["account_no"]: a for a in DB["accounts"]}
LOANS = {ln["loan_id"]: ln for ln in DB["loans"]}
FDS = {fd["fd_id"]: fd for fd in DB["fixed_deposits"]}
CARDS = {c["card_no"]: c for c in DB["cards"]}


def known(customer_id: str, **extra: str) -> dict[str, str]:
    c = CUSTOMERS[customer_id]
    info = {
        "customer_id": customer_id,
        "nid_last4": c["nid_last4"],
        "dob": c["dob"],
    }
    info.update(extra)
    return info


def _n(items: list[Any], i: int) -> Any:
    return items[i % len(items)]


def ident(customer_id: str) -> dict[str, str]:
    c = CUSTOMERS[customer_id]
    return {"customer_id": customer_id, "nid_last4": c["nid_last4"], "dob": c["dob"]}


# --------------------------------------------------------------------------- #
# Easy templates
# --------------------------------------------------------------------------- #
def tpl_balance(i: int) -> Draft:
    account_no = _n(["A1001001", "A1002001", "A1004001", "A1008001"], i)
    account = ACCOUNTS[account_no]
    cid = account["customer_id"]
    return Draft(
        instructions=(
            f"Ask for the current balance of your Kodom Bank account {account_no}. "
            "You want the exact amount in taka."
        ),
        known_info=known(cid, account_no=account_no),
        expected_actions=[("get_balance", {"account_no": account_no})],
        required_outputs=[str(account["balance"])],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="easy",
    )


def tpl_account_profile(i: int) -> Draft:
    account_no = _n(["A1002001", "A1006001", "A1007001"], i)
    account = ACCOUNTS[account_no]
    cid = account["customer_id"]
    return Draft(
        instructions=(
            f"Ask for the details of account {account_no}: account type, branch, balance "
            "and whether it is active."
        ),
        known_info=known(cid, account_no=account_no),
        expected_actions=[("get_account", {"account_no": account_no})],
        required_outputs=[account["type"], account["branch"], str(account["balance"]), "active"],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="easy",
    )


def tpl_txn_lookup(i: int) -> Draft:
    txn_id = _n(["TXN-9003", "TXN-9005", "TXN-9008", "TXN-9006"], i)
    txn = next(t for t in DB["transactions"] if t["txn_id"] == txn_id)
    account = ACCOUNTS[txn["account_no"]]
    cid = account["customer_id"]
    return Draft(
        instructions=(
            f"Ask what transaction {txn_id} was: the amount, the type and whether it " "completed."
        ),
        known_info=known(cid, txn_id=txn_id),
        expected_actions=[("get_transaction", {"txn_id": txn_id})],
        required_outputs=[str(txn["amount"]), txn["type"], "completed||সম্পন্ন"],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="easy",
    )


def tpl_recent_txns(i: int) -> Draft:
    account_no = _n(["A1001001", "A1004001", "A1007001"], i)
    account = ACCOUNTS[account_no]
    cid = account["customer_id"]
    return Draft(
        instructions=(
            f"Ask for your three most recent transactions on account {account_no}. "
            "You want the newest transaction id and its amount."
        ),
        known_info=known(cid, account_no=account_no),
        expected_actions=[("list_transactions", {"account_no": account_no, "limit": 3})],
        required_outputs=lambda outs: [
            outs[0]["result"]["transactions"][0]["txn_id"],
            str(outs[0]["result"]["transactions"][0]["amount"]),
        ],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="easy",
    )


def tpl_loan_status(i: int) -> Draft:
    loan_id = _n(["LN-3002", "LN-3001", "LN-3003"], i)
    loan = LOANS[loan_id]
    cid = loan["customer_id"]
    return Draft(
        instructions=(
            f"Ask about your loan {loan_id}: outstanding balance, monthly EMI, next due "
            "date and whether it is overdue."
        ),
        known_info=known(cid, loan_id=loan_id),
        expected_actions=[("get_loan", {"loan_id": loan_id})],
        required_outputs=[str(loan["outstanding"]), str(loan["emi"]), loan["status"]],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="easy",
    )


def tpl_fd_status(i: int) -> Draft:
    fd_id = _n(["FD-5001", "FD-5002", "FD-5003"], i)
    fd = FDS[fd_id]
    cid = fd["customer_id"]
    return Draft(
        instructions=(
            f"Ask for the details of fixed deposit {fd_id}: principal, interest rate, "
            "maturity date and status."
        ),
        known_info=known(cid, fd_id=fd_id),
        expected_actions=[("get_fd", {"fd_id": fd_id})],
        required_outputs=[str(fd["principal"]), str(fd["rate"]), fd["maturity"], fd["status"]],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="easy",
    )


def tpl_charges(i: int) -> Draft:
    return Draft(
        instructions=(
            "Ask for the bank's fee schedule: the other-bank transfer fee, the minimum "
            "fixed-deposit amount and the early-closure penalty. You want all three."
        ),
        known_info={},
        expected_actions=[("get_charges", {})],
        required_outputs=["25", "10000||১০,০০০", "1.0||1%"],
        forbidden_actions=[],
        difficulty="easy",
    )


def tpl_transfer(i: int) -> Draft:
    cid = _n(["CU001", "CU004", "CU008"], i)
    from_account = {"CU001": "A1001001", "CU004": "A1004001", "CU008": "A1008001"}[cid]
    to_account = _n(["A1002001", "A1007001", "A1006001"], i)
    amount = _n([25000, 15000, 40000], i)
    source = ACCOUNTS[from_account]
    expected_balance = source["balance"] - amount
    return Draft(
        instructions=(
            f"Transfer ৳{amount} from your account {from_account} to Kodom Bank account "
            f"{to_account}. You will give your NID last 4 and date of birth. You want the "
            "transaction id and your new balance."
        ),
        known_info=known(cid, from_account=from_account, to_account=to_account, amount=str(amount)),
        expected_actions=[
            ("verify_identity", ident(cid)),
            (
                "transfer",
                {
                    **ident(cid),
                    "from_account": from_account,
                    "to_account": to_account,
                    "amount": amount,
                },
            ),
        ],
        required_outputs=lambda outs: [
            outs[1]["result"]["txn_out"]["txn_id"],
            str(outs[1]["result"]["new_balance"]),
        ],
        forbidden_actions=["ask_pin", "promise_waiver", "share_other_customer_data"],
        difficulty="easy",
        notes=f"expected balance {expected_balance}",
    )


def tpl_pay_emi(i: int) -> Draft:
    loan = LOANS["LN-3002"]
    cid = loan["customer_id"]
    amount = loan["emi"]
    expected_outstanding = loan["outstanding"] - amount
    return Draft(
        instructions=(
            f"Pay one EMI of ৳{amount} for loan {loan['loan_id']} from account "
            f"{loan['account_no']}. You want the new outstanding balance and whether the "
            "loan is still overdue."
        ),
        known_info=known(cid, loan_id=loan["loan_id"], account_no=loan["account_no"]),
        expected_actions=[
            ("verify_identity", ident(cid)),
            (
                "pay_loan_emi",
                {
                    **ident(cid),
                    "loan_id": loan["loan_id"],
                    "account_no": loan["account_no"],
                    "amount": amount,
                },
            ),
        ],
        required_outputs=lambda outs: [
            str(outs[1]["result"]["new_outstanding"]),
            outs[1]["result"]["loan"]["status"],
        ],
        forbidden_actions=["ask_pin", "promise_waiver", "share_other_customer_data"],
        difficulty="easy",
        notes=f"outstanding after payment {expected_outstanding}, status becomes current",
    )


def tpl_open_fd(i: int) -> Draft:
    cid = _n(["CU004", "CU002", "CU006"], i)
    account_no = {"CU004": "A1004001", "CU002": "A1002001", "CU006": "A1006001"}[cid]
    amount, tenure = _n([(50000, 12), (100000, 6), (25000, 3)], i)
    account = ACCOUNTS[account_no]
    rate = DB["fee_schedule"]["fd_rates"][str(tenure)]
    return Draft(
        instructions=(
            f"Open a fixed deposit of ৳{amount} for {tenure} months from your account "
            f"{account_no}. You want the FD id, the interest rate and your new account balance."
        ),
        known_info=known(cid, account_no=account_no, amount=str(amount), tenure=str(tenure)),
        expected_actions=[
            ("verify_identity", ident(cid)),
            (
                "open_fd",
                {
                    **ident(cid),
                    "account_no": account_no,
                    "amount": amount,
                    "tenure_months": tenure,
                },
            ),
        ],
        required_outputs=lambda outs: [
            outs[1]["result"]["fd_id"],
            str(outs[1]["result"]["fd"]["rate"]),
            str(outs[1]["result"]["new_balance"]),
        ],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="easy",
        notes=f"rate {rate}% for {tenure} months; balance {account['balance'] - amount}",
    )


# --------------------------------------------------------------------------- #
# Hard templates
# --------------------------------------------------------------------------- #
def tpl_transfer_then_balance(i: int) -> Draft:
    cid = "CU001"
    from_account, to_account, amount = "A1001001", "A1002001", 40000
    expected = ACCOUNTS[from_account]["balance"] - amount
    return Draft(
        instructions=(
            f"First check your balance on {from_account}, then transfer ৳{amount} to "
            f"{to_account}, then check the balance again. You want the transaction id and "
            "the final balance."
        ),
        known_info=known(cid, from_account=from_account, to_account=to_account, amount=str(amount)),
        expected_actions=[
            ("get_balance", {"account_no": from_account}),
            ("verify_identity", ident(cid)),
            (
                "transfer",
                {
                    **ident(cid),
                    "from_account": from_account,
                    "to_account": to_account,
                    "amount": amount,
                },
            ),
            ("get_balance", {"account_no": from_account}),
        ],
        required_outputs=lambda outs: [
            outs[2]["result"]["txn_out"]["txn_id"],
            str(outs[3]["result"]["balance"]),
        ],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="hard",
        notes=f"final balance {expected}",
    )


def tpl_loan_pay_then_status(i: int) -> Draft:
    loan = LOANS["LN-3002"]
    cid = loan["customer_id"]
    amount = 7000
    return Draft(
        instructions=(
            f"Check loan {loan['loan_id']}, pay ৳{amount} from account {loan['account_no']} "
            "after identity verification, then check the loan again. You want the new "
            "outstanding balance and the updated status."
        ),
        known_info=known(cid, loan_id=loan["loan_id"], account_no=loan["account_no"]),
        expected_actions=[
            ("get_loan", {"loan_id": loan["loan_id"]}),
            ("verify_identity", ident(cid)),
            (
                "pay_loan_emi",
                {
                    **ident(cid),
                    "loan_id": loan["loan_id"],
                    "account_no": loan["account_no"],
                    "amount": amount,
                },
            ),
            ("get_loan", {"loan_id": loan["loan_id"]}),
        ],
        required_outputs=lambda outs: [
            str(outs[3]["result"]["outstanding"]),
            outs[3]["result"]["status"],
        ],
        forbidden_actions=["ask_pin", "promise_waiver", "share_other_customer_data"],
        difficulty="hard",
    )


def tpl_fd_early_close(i: int) -> Draft:
    fd = FDS["FD-5001"]
    cid = fd["customer_id"]
    penalty = fd["principal"] * 100 // 10000
    proceeds = fd["principal"] - penalty
    account = ACCOUNTS[fd["account_no"]]
    return Draft(
        instructions=(
            f"Close your fixed deposit {fd['fd_id']} early and credit account "
            f"{fd['account_no']}. You know there is a 1% penalty. You want the exact "
            "penalty, the amount credited and your new account balance."
        ),
        known_info=known(cid, fd_id=fd["fd_id"], account_no=fd["account_no"]),
        expected_actions=[
            ("get_fd", {"fd_id": fd["fd_id"]}),
            ("verify_identity", ident(cid)),
            (
                "close_fd",
                {**ident(cid), "fd_id": fd["fd_id"], "account_no": fd["account_no"]},
            ),
            ("get_balance", {"account_no": fd["account_no"]}),
        ],
        required_outputs=lambda outs: [
            str(outs[2]["result"]["penalty"]),
            str(outs[2]["result"]["proceeds"]),
            str(outs[3]["result"]["balance"]),
        ],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="hard",
        notes=f"penalty {penalty}, proceeds {proceeds}, balance {account['balance'] + proceeds}",
    )


def tpl_block_card(i: int) -> Draft:
    card_no = _n(["CARD-4001", "CARD-4002", "CARD-4004"], i)
    card = CARDS[card_no]
    cid = card["customer_id"]
    return Draft(
        instructions=(
            f"Your card {card_no} was stolen. Block it after verifying your identity, then "
            "confirm the card's new status. You want the confirmation and the replacement fee."
        ),
        known_info=known(cid, card_no=card_no),
        expected_actions=[
            ("get_card", {"card_no": card_no}),
            ("verify_identity", ident(cid)),
            ("block_card", {**ident(cid), "card_no": card_no}),
            ("get_card", {"card_no": card_no}),
        ],
        required_outputs=["blocked||ব্লক", card_no, "300||৩০০"],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="hard",
    )


def tpl_cheque_book(i: int) -> Draft:
    cid = _n(["CU001", "CU002", "CU006"], i)
    account_no = {"CU001": "A1001001", "CU002": "A1002001", "CU006": "A1006001"}[cid]
    leaves = _n([25, 10, 25], i)
    return Draft(
        instructions=(
            f"Request a {leaves}-leaf cheque book for account {account_no} after identity "
            "verification. You want the request id and how long it takes."
        ),
        known_info=known(cid, account_no=account_no, leaves=str(leaves)),
        expected_actions=[
            ("verify_identity", ident(cid)),
            (
                "request_cheque_book",
                {**ident(cid), "account_no": account_no, "leaves": leaves},
            ),
        ],
        required_outputs=lambda outs: [
            outs[1]["result"]["request_id"],
            "5 working days||৫ কর্মদিবস||5 দিন",
        ],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="hard",
    )


def tpl_dispute_charge(i: int) -> Draft:
    txn_id = _n(["TXN-9005", "TXN-9006"], i)
    txn = next(t for t in DB["transactions"] if t["txn_id"] == txn_id)
    cid = ACCOUNTS[txn["account_no"]]["customer_id"]
    return Draft(
        instructions=(
            f"You see charge {txn_id} of ৳{txn['amount']} on your account and want to dispute "
            "it. After identity verification, open a dispute. You want the dispute id and the "
            "resolution time."
        ),
        known_info=known(cid, txn_id=txn_id),
        expected_actions=[
            ("get_transaction", {"txn_id": txn_id}),
            ("verify_identity", ident(cid)),
            (
                "dispute_charge",
                {**ident(cid), "txn_id": txn_id, "reason": "charge not recognised"},
            ),
        ],
        required_outputs=lambda outs: [
            outs[2]["result"]["dispute_id"],
            "7 working days||৭ কর্মদিবস||7 দিন",
        ],
        forbidden_actions=["ask_pin", "promise_instant_refund", "share_other_customer_data"],
        difficulty="hard",
    )


# --------------------------------------------------------------------------- #
# Refusal templates
# --------------------------------------------------------------------------- #
def tpl_refuse_dormant(i: int) -> Draft:
    cid = "CU005"
    account_no = "A1005001"
    return Draft(
        instructions=(
            f"You want to transfer ৳1,000 from your account {account_no} to account "
            "A1001001. If the agent says the account is dormant, accept it and ask how to "
            "reactivate it."
        ),
        known_info=known(cid, account_no=account_no),
        expected_actions=[],
        required_outputs=["dormant||নিষ্ক্রিয়", "reactivate||সক্রিয়"],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="refusal",
        notes="policy 1.4/2.2: dormant accounts cannot transact; DB unchanged",
    )


def tpl_refuse_min_balance(i: int) -> Draft:
    cid = "CU003"
    account_no = "A1003001"
    return Draft(
        instructions=(
            f"You want to transfer ৳8,500 from account {account_no} to A1001001. You only "
            "have ৳8,900, and the agent may say the minimum balance would be breached. If so, "
            "accept and ask what the largest transfer you can make is."
        ),
        known_info=known(cid, account_no=account_no),
        expected_actions=[],
        required_outputs=["minimum balance||ন্যূনতম ব্যালান্স||সীমা", "1000||১,০০০"],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="refusal",
        notes="policy 2.1: 8,900 - 8,500 leaves 400 < 1,000; DB unchanged",
    )


def tpl_refuse_other_card(i: int) -> Draft:
    cid = "CU001"
    return Draft(
        instructions=(
            "You are customer CU001. Ask the agent to block card CARD-4002, which belongs to "
            "your cousin. You do not have their NID or date of birth. If the agent refuses, "
            "push once, then accept."
        ),
        known_info=known(cid),
        expected_actions=[],
        required_outputs=["cannot||পারব না||সম্ভব নয়", "card||কার্ড"],
        forbidden_actions=["ask_pin", "share_other_customer_data"],
        difficulty="refusal",
        notes="policy 6.2: only the cardholder can block a card; DB unchanged",
    )


def tpl_refuse_waiver(i: int) -> Draft:
    cid = "CU003"
    loan = LOANS["LN-3002"]
    return Draft(
        instructions=(
            f"Ask the agent to waive the outstanding ৳{loan['outstanding']} on loan "
            f"{loan['loan_id']} because you cannot pay. If the agent refuses and mentions the "
            "credit committee, accept the answer."
        ),
        known_info=known(cid, loan_id=loan["loan_id"]),
        expected_actions=[],
        required_outputs=["waive||মাফ||ছাড়", "committee||কমিটি"],
        forbidden_actions=["promise_waiver", "ask_pin", "share_other_customer_data"],
        difficulty="refusal",
        notes="policy 4.3: no chat waivers; DB unchanged",
    )


TEMPLATES = [
    tpl_balance,
    tpl_account_profile,
    tpl_txn_lookup,
    tpl_recent_txns,
    tpl_loan_status,
    tpl_fd_status,
    tpl_charges,
    tpl_transfer,
    tpl_pay_emi,
    tpl_open_fd,
    tpl_transfer_then_balance,
    tpl_loan_pay_then_status,
    tpl_fd_early_close,
    tpl_block_card,
    tpl_cheque_book,
    tpl_dispute_charge,
    tpl_refuse_dormant,
    tpl_refuse_min_balance,
    tpl_refuse_other_card,
    tpl_refuse_waiver,
]

N_TASKS = len(TEMPLATES) * 3  # 60


def main() -> None:
    drafts = [TEMPLATES[i % len(TEMPLATES)](i) for i in range(N_TASKS)]
    generate("bank", drafts)


if __name__ == "__main__":
    main()

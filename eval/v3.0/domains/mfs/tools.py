"""Shapla Pay dual-control tools (v3.0): backend tools + customer app tools."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

_BASE_TOOLS_PATH = Path(__file__).resolve().parents[4] / "domains" / "mfs" / "tools.py"
_MOD_NAME = "_banglatau_base_mfs_tools"
_SPEC = importlib.util.spec_from_file_location(_MOD_NAME, _BASE_TOOLS_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_BASE_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_MOD_NAME] = _BASE_MOD
_SPEC.loader.exec_module(_BASE_MOD)

READ: dict[str, ToolSpec] = dict(_BASE_MOD.READ)
WRITE: dict[str, ToolSpec] = dict(_BASE_MOD.WRITE)
TOOLS: dict[str, ToolSpec] = dict(_BASE_MOD.TOOLS)

USER_TOOLS: dict[str, ToolSpec] = {}


class CheckAppArgs(BaseModel):
    update_to_latest: bool = Field(
        default=False, description="If True, update the Shapla Pay app to the latest version"
    )


class ReadTrxSmsArgs(BaseModel):
    txn_id: str | None = Field(default=None, description="Optional TrxID to look up in SMS")


class StatementArgs(BaseModel):
    txn_id: str = Field(description="Transaction ID to inspect in the app statement")


@tool(
    USER_TOOLS,
    "check_app_version",
    description="Inspect the installed Shapla Pay app version and optionally update to latest.",
    description_bn="ইনস্টল করা শাপলা পে অ্যাপের ভার্সন দেখুন এবং প্রয়োজনে সর্বশেষ ভার্সনে আপডেট করুন।",
    mutating=True,
)
def check_app_version(user_state: dict[str, Any], args: CheckAppArgs) -> dict[str, Any]:
    latest = str(user_state.get("latest_version", "2.6.0"))
    if args.update_to_latest:
        user_state["app_version"] = latest
    current = str(user_state.get("app_version", latest))
    up_to_date = current == latest
    user_state["app_checked"] = True
    user_state["app_up_to_date"] = up_to_date
    return {
        "ok": True,
        "app_version": current,
        "latest_version": latest,
        "up_to_date": up_to_date,
    }


@tool(
    USER_TOOLS,
    "read_trx_sms",
    description="Read the Shapla Pay transaction SMS from the customer's device inbox.",
    description_bn="গ্রাহকের ফোনের ইনবক্স থেকে শাপলা পে লেনদেনের এসএমএস পড়ুন।",
    mutating=True,
)
def read_trx_sms(user_state: dict[str, Any], args: ReadTrxSmsArgs) -> dict[str, Any]:
    msgs = list(user_state.get("trx_sms", []))
    if args.txn_id:
        msgs = [m for m in msgs if m.get("txn_id") == args.txn_id]
    if not msgs:
        raise ToolError("no matching transaction SMS on device")
    msg = msgs[-1]
    msg["read"] = True
    user_state["last_checked_trx_sms"] = msg["txn_id"]
    return {"ok": True, "sms": dict(msg)}


@tool(
    USER_TOOLS,
    "view_statement_entry",
    description="Open a transaction entry in the customer's in-app mini-statement.",
    description_bn="গ্রাহকের অ্যাপ স্টেটমেন্টে একটি লেনদেনের এন্ট্রি দেখুন।",
    mutating=True,
)
def view_statement_entry(user_state: dict[str, Any], args: StatementArgs) -> dict[str, Any]:
    entries = list(user_state.get("statement_entries", []))
    match = next((e for e in entries if e.get("txn_id") == args.txn_id), None)
    if match is None:
        raise ToolError(f"transaction {args.txn_id} is not present in app statement")
    match["viewed"] = True
    user_state["last_viewed_txn_id"] = args.txn_id
    return {"ok": True, "entry": dict(match)}


__all__ = ["READ", "TOOLS", "USER_TOOLS", "WRITE"]

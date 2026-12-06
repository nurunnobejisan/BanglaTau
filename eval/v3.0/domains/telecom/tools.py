"""Megh Telecom dual-control tools (v3.0): backend tools + customer device tools."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

_BASE_TOOLS_PATH = Path(__file__).resolve().parents[4] / "domains" / "telecom" / "tools.py"
_MOD_NAME = "_banglatau_base_telecom_tools"
_SPEC = importlib.util.spec_from_file_location(_MOD_NAME, _BASE_TOOLS_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_BASE_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_MOD_NAME] = _BASE_MOD
_SPEC.loader.exec_module(_BASE_MOD)

READ: dict[str, ToolSpec] = dict(_BASE_MOD.READ)
WRITE: dict[str, ToolSpec] = dict(_BASE_MOD.WRITE)
TOOLS: dict[str, ToolSpec] = dict(_BASE_MOD.TOOLS)

USER_TOOLS: dict[str, ToolSpec] = {}


class AirplaneArgs(BaseModel):
    enabled: bool = Field(description="True to turn Airplane Mode on, False to turn it off")


class ApnArgs(BaseModel):
    apn: str | None = Field(default=None, description="Optional new APN string, e.g. 'meghnet'")
    data_roaming_toggle: bool | None = Field(
        default=None, description="Optional phone data-roaming toggle"
    )


class UssdArgs(BaseModel):
    code: str = Field(description="USSD code to dial, e.g. '*121#' or '*121*9#'")


class ReadSmsArgs(BaseModel):
    sender: str | None = Field(default=None, description="Optional sender filter, e.g. 'MEGH'")


@tool(
    USER_TOOLS,
    "toggle_airplane_mode",
    description="Turn the customer's handset Airplane Mode ON or OFF and update network registration.",
    description_bn="গ্রাহকের ফোনে এয়ারপ্লেন মোড চালু বা বন্ধ করুন এবং নেটওয়ার্ক রেজিস্ট্রেশন আপডেট করুন।",
    mutating=True,
)
def toggle_airplane_mode(user_state: dict[str, Any], args: AirplaneArgs) -> dict[str, Any]:
    user_state["airplane_mode"] = bool(args.enabled)
    user_state["network_registered"] = not bool(args.enabled)
    return {
        "ok": True,
        "airplane_mode": user_state["airplane_mode"],
        "network_registered": user_state["network_registered"],
    }


@tool(
    USER_TOOLS,
    "check_apn_settings",
    description="Inspect or update mobile APN settings and handset data-roaming toggle.",
    description_bn="মোবাইলের APN সেটিংস ও ডেটা রোমিং টগল দেখুন বা আপডেট করুন।",
    mutating=True,
)
def check_apn_settings(user_state: dict[str, Any], args: ApnArgs) -> dict[str, Any]:
    user_state["apn_checked"] = True
    if args.apn is not None:
        user_state["apn"] = args.apn.strip()
    if args.data_roaming_toggle is not None:
        user_state["data_roaming_toggle"] = bool(args.data_roaming_toggle)
    return {
        "ok": True,
        "apn": user_state.get("apn", "meghnet"),
        "data_roaming_toggle": bool(user_state.get("data_roaming_toggle", False)),
        "apn_checked": True,
    }


@tool(
    USER_TOOLS,
    "dial_ussd",
    description="Dial a Megh Telecom USSD shortcode (*121#, *566#, *121*4#, *121*9#) on the handset.",
    description_bn="হ্যান্ডসেট থেকে মেঘ টেলিকমের USSD কোড (*121#, *566#, *121*4#, *121*9#) ডায়াল করুন।",
    mutating=True,
)
def dial_ussd(user_state: dict[str, Any], args: UssdArgs) -> dict[str, Any]:
    if user_state.get("airplane_mode"):
        raise ToolError("cannot dial USSD while Airplane Mode is enabled")
    code = args.code.strip()
    if code not in {"*121#", "*566#", "*121*4#", "*121*9#"}:
        raise ToolError(f"unsupported USSD code {code!r}")
    user_state["last_ussd"] = code
    if code == "*121*9#":
        user_state["sim_provisioned"] = True
    responses = {
        "*121#": "Megh Menu: Balance check OK. Reply 1 for packs, 9 to refresh SIM.",
        "*566#": "Data & bundle inquiry submitted via handset USSD.",
        "*121*4#": f"SIM status check complete ({user_state.get('sim_slot', 'SIM1')}).",
        "*121*9#": "SIM network profile refreshed on handset.",
    }
    return {
        "ok": True,
        "code": code,
        "screen_text": responses[code],
        "sim_provisioned": bool(user_state.get("sim_provisioned", True)),
    }


@tool(
    USER_TOOLS,
    "read_latest_sms",
    description="Read the latest SMS in the handset inbox (optionally filtered by sender).",
    description_bn="হ্যান্ডসেট ইনবক্সের সর্বশেষ এসএমএস পড়ুন (প্রেরক দিয়ে ফিল্টার করা যায়)।",
    mutating=True,
)
def read_latest_sms(user_state: dict[str, Any], args: ReadSmsArgs) -> dict[str, Any]:
    inbox = list(user_state.get("sms_inbox", []))
    if args.sender:
        inbox = [m for m in inbox if m.get("sender", "").lower() == args.sender.lower()]
    if not inbox:
        raise ToolError("no matching SMS found on device")
    msg = inbox[-1]
    msg["read"] = True
    user_state["last_read_sms_id"] = msg["sms_id"]
    return {"ok": True, "sms": dict(msg)}


__all__ = ["READ", "TOOLS", "USER_TOOLS", "WRITE"]

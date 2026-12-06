"""Cross-domain composite tools across Shapla Pay (mfs), KenaBazaar (fcommerce), and DeshCourier (logistics)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

from banglatau.domain_api import ToolError, ToolSpec, tool
from pydantic import BaseModel, Field

READ: dict[str, ToolSpec] = {}
WRITE: dict[str, ToolSpec] = {}
TOOLS: dict[str, ToolSpec] = {}

_ROOT = Path(__file__).resolve().parents[4]


def _load_tools_module(mod_name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(mod_name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


_MFS_MOD = _load_tools_module("_banglatau_cross_mfs", _ROOT / "domains" / "mfs" / "tools.py")
_FC_MOD = _load_tools_module("_banglatau_cross_fc", _ROOT / "domains" / "fcommerce" / "tools.py")
_LOG_MOD = _load_tools_module(
    "_banglatau_cross_log", _ROOT / "eval" / "v3.0" / "domains" / "logistics" / "tools.py"
)


def _wrap_slice_tools(prefix: str, slice_key: str, source_mod: Any) -> None:
    for name, spec in source_mod.TOOLS.items():
        wrapped_name = f"{prefix}_{name}"

        def _make_fn(orig_fn: Any, skey: str) -> Any:
            def _fn(db: dict[str, Any], args: BaseModel) -> dict[str, Any]:
                sub_db = db.get(skey)
                if not isinstance(sub_db, dict):
                    raise ToolError(f"missing composite state slice {skey!r}")
                return orig_fn(sub_db, args)

            return _fn

        target = WRITE if spec.mutating else READ
        target[wrapped_name] = ToolSpec(
            name=wrapped_name,
            description=f"[{slice_key}] {spec.description}",
            description_bn=f"[{slice_key}] {spec.description_bn}" if spec.description_bn else "",
            args_model=spec.args_model,
            fn=_make_fn(spec.fn, slice_key),
            mutating=spec.mutating,
        )


_wrap_slice_tools("mfs", "mfs", _MFS_MOD)
_wrap_slice_tools("fc", "fcommerce", _FC_MOD)
_wrap_slice_tools("log", "logistics", _LOG_MOD)


class CrossRefundArgs(BaseModel):
    order_id: str = Field(description="KenaBazaar order ID (already cancelled or returned)")
    customer_id: str = Field(description="KenaBazaar customer ID, e.g. C001")
    phone_last4: str = Field(description="Last 4 digits of KenaBazaar registered phone")
    mfs_phone: str = Field(description="Shapla Pay wallet number to credit refund to")
    nid_last4: str = Field(description="Shapla Pay NID last 4 digits")
    dob: str = Field(description="Shapla Pay DOB YYYY-MM-DD")


class CrossRerouteArgs(BaseModel):
    order_id: str = Field(description="KenaBazaar order ID")
    customer_id: str = Field(description="KenaBazaar customer ID")
    phone_last4: str = Field(description="Last 4 digits of KenaBazaar phone")
    parcel_id: str = Field(description="DeshCourier parcel ID")
    new_address: str = Field(description="New delivery street address")
    new_hub: str = Field(description="Updated DeshCourier destination hub")
    courier_phone: str = Field(description="DeshCourier sender phone")
    nid_last4: str = Field(description="DeshCourier NID last 4 digits")
    dob: str = Field(description="DeshCourier DOB YYYY-MM-DD")


@tool(
    WRITE,
    "cross_settle_order_refund_to_mfs",
    description=(
        "Settle a cancelled KenaBazaar order's refund directly into the customer's "
        "verified Shapla Pay MFS wallet (checks both customer profiles)."
    ),
    description_bn=(
        "বাতিল হওয়া কেনাবাজার অর্ডারের রিফান্ড যাচাইকৃত শাপলা পে ওয়ালেটে সমন্বয় করুন।"
    ),
    mutating=True,
)
def cross_settle_order_refund_to_mfs(
    db: dict[str, Any], args: CrossRefundArgs
) -> dict[str, Any]:
    fc_db = db["fcommerce"]
    mfs_db = db["mfs"]

    _FC_MOD._check_identity(fc_db, args.customer_id, args.phone_last4)
    order = _FC_MOD._own_order(fc_db, args.order_id, args.customer_id)
    if order["status"] not in {"cancelled", "returned"}:
        raise ToolError("order must be cancelled or returned before MFS refund settlement")
    if order.get("mfs_refunded"):
        raise ToolError("MFS refund already settled for this order")

    mfs_acc = _MFS_MOD._check_identity(mfs_db, args.mfs_phone, args)
    refund_amt = int(order["total"])
    mfs_acc["balance"] += refund_amt
    order["mfs_refunded"] = True
    txn_id = _MFS_MOD._next_id(mfs_db, "txn", "T")
    mfs_db["transactions"].append(
        {
            "txn_id": txn_id,
            "type": "merchant_refund",
            "from": "MERCHANT-KENABAZAAR",
            "to": mfs_acc["phone"],
            "amount": refund_amt,
            "fee": 0,
            "status": "completed",
            "at": mfs_db["meta"]["today"] + "T12:00:00",
            "note": f"KenaBazaar refund for {order['order_id']}",
        }
    )
    return {
        "ok": True,
        "order_id": order["order_id"],
        "refund_amount": refund_amt,
        "mfs_txn_id": txn_id,
        "new_mfs_balance": mfs_acc["balance"],
    }


@tool(
    WRITE,
    "cross_sync_order_courier_reroute",
    description=(
        "Verify both KenaBazaar order ownership and DeshCourier sender identity, then "
        "reroute the courier parcel to the new hub/address."
    ),
    description_bn=(
        "কেনাবাজার অর্ডার এবং দেশ কুরিয়ার পরিচয় উভয়ই যাচাই করে পার্সেল রিরুট করুন।"
    ),
    mutating=True,
)
def cross_sync_order_courier_reroute(
    db: dict[str, Any], args: CrossRerouteArgs
) -> dict[str, Any]:
    fc_db = db["fcommerce"]
    log_db = db["logistics"]

    _FC_MOD._check_identity(fc_db, args.customer_id, args.phone_last4)
    order = _FC_MOD._own_order(fc_db, args.order_id, args.customer_id)
    if order["status"] == "delivered":
        raise ToolError("cannot reroute courier for a delivered KenaBazaar order")

    reroute_res = _LOG_MOD.reroute_delivery_address(
        log_db,
        _LOG_MOD.RerouteArgs(
            phone=args.courier_phone,
            nid_last4=args.nid_last4,
            dob=args.dob,
            parcel_id=args.parcel_id,
            new_address=args.new_address,
            new_hub=args.new_hub,
        ),
    )
    order["address"] = args.new_address
    return {"ok": True, "order_id": order["order_id"], **reroute_res}


TOOLS.update(READ)
TOOLS.update(WRITE)

__all__ = ["READ", "TOOLS", "WRITE"]

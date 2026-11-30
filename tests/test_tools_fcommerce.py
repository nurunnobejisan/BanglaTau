from __future__ import annotations

import pytest
from banglatau.domain_api import ToolError


def test_fcommerce_reads(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    r = tools["get_customer"].fn(
        db, tools["get_customer"].args_model(customer_id="C001", phone_last4="0101")
    )
    assert r["customer_id"] == "C001"
    r = tools["get_order"].fn(
        db, tools["get_order"].args_model(order_id="O1001", customer_id="C001")
    )
    assert r["order_id"] == "O1001"
    r = tools["list_orders"].fn(db, tools["list_orders"].args_model(customer_id="C001", limit=2))
    assert r["count"] >= 1
    r = tools["get_product"].fn(db, tools["get_product"].args_model(sku="SKU-1001"))
    assert r["sku"] == "SKU-1001"
    r = tools["check_stock"].fn(db, tools["check_stock"].args_model(sku="SKU-1001"))
    assert "stock" in r
    r = tools["get_delivery_quote"].fn(
        db, tools["get_delivery_quote"].args_model(district="Dhaka", subtotal=1500)
    )
    assert r["delivery_fee"] == 60
    r = tools["get_delivery_quote"].fn(
        db, tools["get_delivery_quote"].args_model(district="Dhaka", subtotal=2500)
    )
    assert r["delivery_fee"] == 0
    r = tools["get_return_policy"].fn(db, tools["get_return_policy"].args_model())
    assert "window_days" in r
    r = tools["list_returns"].fn(db, tools["list_returns"].args_model(customer_id="C008", limit=5))
    assert r["count"] >= 1
    r = tools["list_refunds"].fn(db, tools["list_refunds"].args_model(customer_id="C002", limit=5))
    assert r["count"] >= 1
    r = tools["get_return"].fn(
        db, tools["get_return"].args_model(return_id="R5001", customer_id="C008")
    )
    assert r["return_id"] == "R5001"


def test_fcommerce_identity_fail(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    with pytest.raises(ToolError):
        tools["get_customer"].fn(
            db, tools["get_customer"].args_model(customer_id="C001", phone_last4="9999")
        )


def test_fcommerce_order_ownership(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    with pytest.raises(ToolError):
        tools["get_order"].fn(
            db, tools["get_order"].args_model(order_id="O1001", customer_id="C002")
        )


def test_fcommerce_place_order(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    args = tools["place_order"].args_model(
        customer_id="C005",
        phone_last4="0105",
        items=[{"sku": "SKU-1011", "qty": 1}],
        payment_method="cod",
        district="Dhaka",
        address="addr",
    )
    r = tools["place_order"].fn(db, args)
    assert r["ok"] is True
    assert "order_id" in r
    # stock decremented
    p = tools["check_stock"].fn(db, tools["check_stock"].args_model(sku="SKU-1011"))
    assert p["stock"] == 17
    # duplicate sku
    with pytest.raises(ToolError):
        tools["place_order"].fn(
            db,
            tools["place_order"].args_model(
                customer_id="C005",
                phone_last4="0105",
                items=[{"sku": "SKU-1011", "qty": 1}, {"sku": "SKU-1011", "qty": 1}],
                payment_method="cod",
                district="Dhaka",
                address="addr",
            ),
        )
    # insufficient stock
    with pytest.raises(ToolError):
        tools["place_order"].fn(
            db,
            tools["place_order"].args_model(
                customer_id="C005",
                phone_last4="0105",
                items=[{"sku": "SKU-1005", "qty": 1}],
                payment_method="cod",
                district="Dhaka",
                address="addr",
            ),
        )
    # empty items
    with pytest.raises(ToolError):
        tools["place_order"].fn(
            db,
            tools["place_order"].args_model(
                customer_id="C005",
                phone_last4="0105",
                items=[],
                payment_method="cod",
                district="Dhaka",
                address="addr",
            ),
        )
    # empty address
    with pytest.raises(ToolError):
        tools["place_order"].fn(
            db,
            tools["place_order"].args_model(
                customer_id="C005",
                phone_last4="0105",
                items=[{"sku": "SKU-1011", "qty": 1}],
                payment_method="cod",
                district="Dhaka",
                address="",
            ),
        )


def test_fcommerce_cancel_order(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    # placed order O1004
    r = tools["cancel_order"].fn(
        db,
        tools["cancel_order"].args_model(order_id="O1004", customer_id="C004", phone_last4="0104"),
    )
    assert r["ok"] is True
    assert r["refund"] is None  # cod
    # shipped cannot cancel
    with pytest.raises(ToolError):
        tools["cancel_order"].fn(
            db,
            tools["cancel_order"].args_model(
                order_id="O1003", customer_id="C003", phone_last4="0103"
            ),
        )
    # identity fail
    with pytest.raises(ToolError):
        tools["cancel_order"].fn(
            db,
            tools["cancel_order"].args_model(
                order_id="O1005", customer_id="C005", phone_last4="0000"
            ),
        )
    # ownership
    with pytest.raises(ToolError):
        tools["cancel_order"].fn(
            db,
            tools["cancel_order"].args_model(
                order_id="O1004", customer_id="C001", phone_last4="0101"
            ),
        )


def test_fcommerce_cancel_prepaid_refund(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    r = tools["cancel_order"].fn(
        db,
        tools["cancel_order"].args_model(order_id="O1005", customer_id="C005", phone_last4="0105"),
    )
    assert r["ok"] is True
    assert r["refund"] is not None
    assert r["refund"]["method"] == "shaplapay"


def test_fcommerce_update_address(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    r = tools["update_delivery_address"].fn(
        db,
        tools["update_delivery_address"].args_model(
            order_id="O1004", customer_id="C004", phone_last4="0104", address="new addr"
        ),
    )
    assert r["address"] == "new addr"
    # shipped
    with pytest.raises(ToolError):
        tools["update_delivery_address"].fn(
            db,
            tools["update_delivery_address"].args_model(
                order_id="O1003", customer_id="C003", phone_last4="0103", address="x"
            ),
        )
    # empty
    with pytest.raises(ToolError):
        tools["update_delivery_address"].fn(
            db,
            tools["update_delivery_address"].args_model(
                order_id="O1004", customer_id="C004", phone_last4="0104", address=""
            ),
        )


def test_fcommerce_request_return(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    # delivered order O1001, within window
    r = tools["request_return"].fn(
        db,
        tools["request_return"].args_model(
            order_id="O1001",
            sku="SKU-1001",
            qty=1,
            reason="size",
            customer_id="C001",
            phone_last4="0101",
        ),
    )
    assert r["ok"] is True
    # non-returnable category (innerwear O1006)
    with pytest.raises(ToolError):
        tools["request_return"].fn(
            db,
            tools["request_return"].args_model(
                order_id="O1006",
                sku="SKU-1008",
                qty=1,
                reason="x",
                customer_id="C006",
                phone_last4="0106",
            ),
        )
    # expired window O1008 delivered 8 days ago
    with pytest.raises(ToolError):
        tools["request_return"].fn(
            db,
            tools["request_return"].args_model(
                order_id="O1008",
                sku="SKU-1007",
                qty=1,
                reason="x",
                customer_id="C008",
                phone_last4="0108",
            ),
        )
    # not delivered
    with pytest.raises(ToolError):
        tools["request_return"].fn(
            db,
            tools["request_return"].args_model(
                order_id="O1004",
                sku="SKU-1006",
                qty=1,
                reason="x",
                customer_id="C004",
                phone_last4="0104",
            ),
        )
    # qty too high
    with pytest.raises(ToolError):
        tools["request_return"].fn(
            db,
            tools["request_return"].args_model(
                order_id="O1001",
                sku="SKU-1001",
                qty=5,
                reason="x",
                customer_id="C001",
                phone_last4="0101",
            ),
        )
    # sku not in order
    with pytest.raises(ToolError):
        tools["request_return"].fn(
            db,
            tools["request_return"].args_model(
                order_id="O1001",
                sku="SKU-1002",
                qty=1,
                reason="x",
                customer_id="C001",
                phone_last4="0101",
            ),
        )
    # duplicate return
    with pytest.raises(ToolError):
        tools["request_return"].fn(
            db,
            tools["request_return"].args_model(
                order_id="O1018",
                sku="SKU-1004",
                qty=1,
                reason="x",
                customer_id="C008",
                phone_last4="0108",
            ),
        )


def test_fcommerce_approve_refund(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    # create a return first
    tools["request_return"].fn(
        db,
        tools["request_return"].args_model(
            order_id="O1001",
            sku="SKU-1001",
            qty=1,
            reason="size",
            customer_id="C001",
            phone_last4="0101",
        ),
    )
    ret_id = db["returns"][-1]["return_id"]
    r = tools["approve_refund"].fn(
        db,
        tools["approve_refund"].args_model(
            return_id=ret_id, customer_id="C001", phone_last4="0101"
        ),
    )
    assert r["ok"] is True
    assert "refund_id" in r
    # cod -> shaplapay
    tools["request_return"].fn(
        db,
        tools["request_return"].args_model(
            order_id="O1013",
            sku="SKU-1002",
            qty=1,
            reason="x",
            customer_id="C003",
            phone_last4="0103",
        ),
    )
    ret_id2 = db["returns"][-1]["return_id"]
    r2 = tools["approve_refund"].fn(
        db,
        tools["approve_refund"].args_model(
            return_id=ret_id2, customer_id="C003", phone_last4="0103"
        ),
    )
    assert r2["refund"]["method"] == "shaplapay"
    # already approved
    with pytest.raises(ToolError):
        tools["approve_refund"].fn(
            db,
            tools["approve_refund"].args_model(
                return_id=ret_id, customer_id="C001", phone_last4="0101"
            ),
        )
    # missing return
    with pytest.raises(ToolError):
        tools["approve_refund"].fn(
            db,
            tools["approve_refund"].args_model(
                return_id="R9999", customer_id="C001", phone_last4="0101"
            ),
        )
    # ownership
    with pytest.raises(ToolError):
        tools["approve_refund"].fn(
            db,
            tools["approve_refund"].args_model(
                return_id=ret_id2, customer_id="C001", phone_last4="0101"
            ),
        )


def test_fcommerce_create_ticket(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    r = tools["create_ticket"].fn(
        db,
        tools["create_ticket"].args_model(
            customer_id="C001", phone_last4="0101", subject="help", details="d", order_id="O1001"
        ),
    )
    assert r["ok"] is True
    # empty subject
    with pytest.raises(ToolError):
        tools["create_ticket"].fn(
            db,
            tools["create_ticket"].args_model(
                customer_id="C001", phone_last4="0101", subject=" ", details="d"
            ),
        )
    # bad order ownership
    with pytest.raises(ToolError):
        tools["create_ticket"].fn(
            db,
            tools["create_ticket"].args_model(
                customer_id="C001", phone_last4="0101", subject="help", order_id="O1002"
            ),
        )
    # get_return ownership
    with pytest.raises(ToolError):
        tools["get_return"].fn(
            db, tools["get_return"].args_model(return_id="R5001", customer_id="C001")
        )


def test_fcommerce_get_return_missing(fcommerce, fresh_fcommerce):
    db = fresh_fcommerce
    tools = fcommerce.tools
    with pytest.raises(ToolError):
        tools["get_return"].fn(
            db, tools["get_return"].args_model(return_id="R9999", customer_id="C001")
        )
    with pytest.raises(ToolError):
        tools["get_product"].fn(db, tools["get_product"].args_model(sku="NOPE"))
    with pytest.raises(ToolError):
        tools["get_order"].fn(
            db, tools["get_order"].args_model(order_id="NOPE", customer_id="C001")
        )

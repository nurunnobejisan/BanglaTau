"""Deterministic synthetic document & receipt rendering for BanglaTau-Vision (C7)."""

from __future__ import annotations

from banglatau.vision.render import (
    encode_multimodal_content,
    render_artifact,
    render_meter_lcd_png,
    render_receipt_png,
    render_shipping_label_png,
)

__all__ = [
    "encode_multimodal_content",
    "render_artifact",
    "render_meter_lcd_png",
    "render_receipt_png",
    "render_shipping_label_png",
]

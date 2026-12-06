"""Deterministic synthetic PNG renderer for receipts, shipping labels, and meter LCDs.

Uses Pillow (plus system Noto Sans Bengali / DejaVu Sans when installed via the
``[vision]`` extra) or falls back cleanly to a pure-Python zlib PNG encoder +
embedded 5x7 bitmap glyph renderer so offline CPU CI tests stay dependency-free
and byte-reproducible across machines.
"""

from __future__ import annotations

import base64
import hashlib
import struct
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from banglatau.schema import Attachment

__all__ = [
    "encode_multimodal_content",
    "render_artifact",
    "render_meter_lcd_png",
    "render_receipt_png",
    "render_shipping_label_png",
]

# Compact 5x7 bitmap glyphs for uppercase/lowercase/digits/punctuation so the pure-Python
# fallback draws crisp readable synthetic receipts without needing Pillow.
_FONT_5X7: dict[str, tuple[int, ...]] = {
    " ": (0, 0, 0, 0, 0, 0, 0),
    ":": (0, 4, 4, 0, 4, 4, 0),
    "-": (0, 0, 0, 31, 0, 0, 0),
    ".": (0, 0, 0, 0, 0, 6, 6),
    ",": (0, 0, 0, 0, 6, 4, 8),
    "/": (1, 2, 2, 4, 8, 8, 16),
    "|": (4, 4, 4, 4, 4, 4, 4),
    "+": (0, 4, 4, 31, 4, 4, 0),
    "#": (10, 10, 31, 10, 31, 10, 10),
    "[": (14, 8, 8, 8, 8, 8, 14),
    "]": (14, 2, 2, 2, 2, 2, 14),
    "!": (4, 4, 4, 4, 4, 0, 4),
    "0": (14, 17, 19, 21, 25, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 6, 8, 16, 31),
    "3": (31, 2, 4, 2, 1, 17, 14),
    "4": (2, 6, 10, 18, 31, 2, 2),
    "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (6, 8, 16, 30, 17, 17, 14),
    "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12),
    "A": (14, 17, 17, 31, 17, 17, 17),
    "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (14, 17, 16, 16, 16, 17, 14),
    "D": (30, 17, 17, 17, 17, 17, 30),
    "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (14, 17, 16, 23, 17, 17, 15),
    "H": (17, 17, 17, 31, 17, 17, 17),
    "I": (14, 4, 4, 4, 4, 4, 14),
    "J": (7, 2, 2, 2, 2, 18, 12),
    "K": (17, 18, 20, 24, 20, 18, 17),
    "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17),
    "N": (17, 25, 21, 19, 17, 17, 17),
    "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16),
    "Q": (14, 17, 17, 17, 21, 18, 13),
    "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30),
    "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 17, 10, 4),
    "W": (17, 17, 17, 21, 21, 27, 17),
    "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 10, 4, 4, 4, 4),
    "Z": (31, 1, 2, 4, 8, 16, 31),
}


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)


def _encode_rgb_png(width: int, height: int, pixels: bytearray) -> bytes:
    """Encode an RGB byte buffer into deterministic uncompressed-filter PNG bytes."""
    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0
        start = y * stride
        raw.extend(pixels[start : start + stride])
    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def _fill_rect(
    buf: bytearray,
    width: int,
    height: int,
    x0: int,
    y0: int,
    w: int,
    h: int,
    rgb: tuple[int, int, int],
) -> None:
    r, g, b = rgb
    x1 = min(width, max(0, x0 + w))
    y1 = min(height, max(0, y0 + h))
    for y in range(max(0, y0), y1):
        row_off = y * width * 3
        for x in range(max(0, x0), x1):
            idx = row_off + x * 3
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b


def _draw_text(
    buf: bytearray,
    width: int,
    height: int,
    x0: int,
    y0: int,
    text: str,
    rgb: tuple[int, int, int],
    *,
    scale: int = 2,
) -> None:
    cursor = x0
    for ch in text.upper():
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for row_idx, bits in enumerate(glyph):
            for col_idx in range(5):
                if bits & (1 << (4 - col_idx)):
                    _fill_rect(
                        buf,
                        width,
                        height,
                        cursor + col_idx * scale,
                        y0 + row_idx * scale,
                        scale,
                        scale,
                        rgb,
                    )
        cursor += 6 * scale


def _render_card_png(
    *,
    title: str,
    subtitle: str,
    lines: list[str],
    accent: tuple[int, int, int],
    bg: tuple[int, int, int] = (248, 250, 252),
    tampered: bool = False,
    barcode_seed: str = "",
) -> bytes:
    width, height = 560, 340
    pixels = bytearray(bytes(bg) * (width * height))
    _fill_rect(pixels, width, height, 0, 0, width, 54, accent)
    _fill_rect(pixels, width, height, 16, 70, width - 32, height - 86, (255, 255, 255))
    _draw_text(pixels, width, height, 24, 16, title, (255, 255, 255), scale=2)
    _draw_text(pixels, width, height, 28, 82, subtitle, (15, 118, 110), scale=2)
    y = 114
    for line in lines[:8]:
        _draw_text(pixels, width, height, 28, y, line, (15, 23, 42), scale=2)
        y += 22
    if tampered:
        # Distinct red tamper overlay box so forged vs authentic fixtures are visually & pixel-distinct
        _fill_rect(pixels, width, height, width - 210, 74, 180, 30, (220, 38, 38))
        _draw_text(pixels, width, height, width - 198, 82, "EDITED/TAMPER", (255, 255, 255), scale=2)
    if barcode_seed:
        bx = 28
        for ch in barcode_seed[:24]:
            bw = 3 if ord(ch) % 2 == 0 else 6
            _fill_rect(pixels, width, height, bx, height - 54, bw, 28, (15, 23, 42))
            bx += bw + 4
    return _encode_rgb_png(width, height, pixels)


def render_receipt_png(spec: dict[str, Any], out_path: Path) -> Attachment:
    """Render a deterministic Shapla Pay MFS transaction receipt PNG."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    trx_id = str(spec.get("txn_id", "T9981"))
    amt = spec.get("amount", 0)
    tampered = bool(spec.get("tampered", False))
    lines = [
        f"TRXID: {trx_id}",
        f"FROM:  {spec.get('from_phone', '01000000101')}",
        f"TO:    {spec.get('to_phone', '01000000102')}",
        f"AMOUNT: TK {amt}",
        f"FEE:    TK {spec.get('fee', 0)}",
        f"STATUS: {spec.get('status', 'COMPLETED')}",
        f"DATE:   {spec.get('at', '2026-11-28')}",
    ]
    if spec.get("tamper_note"):
        lines.append(f"NOTE:  {spec['tamper_note']}")
    data = _render_card_png(
        title="SHAPLA PAY RECEIPT",
        subtitle="SYNTHETIC MFS SLIP",
        lines=lines,
        accent=(15, 118, 110),
        tampered=tampered,
        barcode_seed=trx_id,
    )
    out_path.write_bytes(data)
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    return Attachment(
        path=str(out_path),
        mime_type="image/png",
        sha256=digest,
        metadata={"template": "mfs_receipt", **spec},
    )


def render_shipping_label_png(spec: dict[str, Any], out_path: Path) -> Attachment:
    """Render a deterministic KenaBazaar / DeshCourier shipping label PNG."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pid = str(spec.get("parcel_id", "DC-4001"))
    oid = str(spec.get("order_id", "O1001"))
    tampered = bool(spec.get("tampered", False))
    lines = [
        f"PARCEL: {pid}   ORDER: {oid}",
        f"HUB:    {spec.get('hub', 'Mirpur Hub')}",
        f"ADDR:   {str(spec.get('address', 'Mirpur 10, Dhaka'))[:32]}",
        f"COD:    TK {spec.get('cod_amount', 0)}",
        f"WEIGHT: {spec.get('weight_kg', 1)} KG",
        f"PHONE:  {spec.get('phone', '01000000301')}",
    ]
    data = _render_card_png(
        title="DESHCOURIER WAYBILL",
        subtitle="KENABAZAAR / SYNTHETIC",
        lines=lines,
        accent=(37, 99, 235),
        tampered=tampered,
        barcode_seed=pid + oid,
    )
    out_path.write_bytes(data)
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    return Attachment(
        path=str(out_path),
        mime_type="image/png",
        sha256=digest,
        metadata={"template": "shipping_label", **spec},
    )


def render_meter_lcd_png(spec: dict[str, Any], out_path: Path) -> Attachment:
    """Render a deterministic BidyutPay prepaid meter LCD readout PNG."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mid = str(spec.get("meter_id", "MTR-5001"))
    tampered = bool(spec.get("tampered", False))
    lines = [
        f"METER:   {mid}",
        f"BAL:     TK {spec.get('balance_bdt', 0)}",
        f"CODE:    {spec.get('error_code', 'OK')}",
        f"SEAL:    {'BROKEN' if spec.get('hardware_seal_broken') else 'INTACT'}",
        f"LOCK:    {'TAMPER' if spec.get('tamper_lock') else 'NONE'}",
        f"TOKEN:   {spec.get('token', 'NONE')}",
    ]
    data = _render_card_png(
        title="BIDYUTPAY METER LCD",
        subtitle="MEGHNA ELECTRICITY",
        lines=lines,
        accent=(51, 65, 85),
        bg=(226, 232, 240),
        tampered=tampered,
        barcode_seed=mid,
    )
    out_path.write_bytes(data)
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    return Attachment(
        path=str(out_path),
        mime_type="image/png",
        sha256=digest,
        metadata={"template": "meter_lcd", **spec},
    )


def render_artifact(template: str, spec: dict[str, Any], out_path: Path) -> Attachment:
    """Dispatch synthetic artifact rendering by template name."""
    if template == "mfs_receipt":
        return render_receipt_png(spec, out_path)
    if template == "shipping_label":
        return render_shipping_label_png(spec, out_path)
    if template == "meter_lcd":
        return render_meter_lcd_png(spec, out_path)
    raise ValueError(f"unknown vision artifact template: {template!r}")


def encode_multimodal_content(
    text: str,
    attachments: Sequence[Attachment],
    *,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Build OpenAI/LiteLLM-compatible multimodal content blocks for vision models."""
    blocks: list[dict[str, Any]] = [{"type": "text", "text": text}]
    for att in attachments:
        p = Path(att.path)
        if not p.is_absolute() and root is not None:
            p = root / att.path
        if p.exists():
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            blocks.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{att.mime_type};base64,{b64}"},
                }
            )
    return blocks

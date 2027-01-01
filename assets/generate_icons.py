#!/usr/bin/env python3
"""Generate crisp PNG and multi-size ICO icons for GAS-Relay-Kit."""

from __future__ import annotations

import pathlib
import struct

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QPointF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)

ROOT = pathlib.Path(__file__).resolve().parent


def _render_icon(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = float(size)

    # Rounded square dark slate background with subtle cyan-blue rim
    pad = s * 0.06
    rect_size = s - pad * 2
    radius = s * 0.22

    bg = QLinearGradient(0, 0, s, s)
    bg.setColorAt(0.0, QColor("#0f172a"))
    bg.setColorAt(1.0, QColor("#1e293b"))
    p.setBrush(bg)
    border_pen = QPen(QColor("#38bdf8"), max(1.0, s * 0.03))
    p.setPen(border_pen)
    p.drawRoundedRect(pad, pad, rect_size, rect_size, radius, radius)

    # Shield shape in center
    shield = QPainterPath()
    cx = s * 0.5
    top_y = s * 0.20
    mid_y = s * 0.53
    bot_y = s * 0.82
    w = s * 0.27
    shield.moveTo(cx, top_y)
    shield.lineTo(cx + w, top_y + s * 0.09)
    shield.cubicTo(cx + w, mid_y + s * 0.14, cx + s * 0.12, bot_y - s * 0.04, cx, bot_y)
    shield.cubicTo(cx - s * 0.12, bot_y - s * 0.04, cx - w, mid_y + s * 0.14, cx - w, top_y + s * 0.09)
    shield.closeSubpath()

    sg = QLinearGradient(cx, top_y, cx, bot_y)
    sg.setColorAt(0.0, QColor("#38bdf8"))
    sg.setColorAt(0.55, QColor("#0ea5e9"))
    sg.setColorAt(1.0, QColor("#22c55e"))
    p.setBrush(sg)
    p.setPen(QPen(QColor("#e0f2fe"), max(0.8, s * 0.015)))
    p.drawPath(shield)

    # Crisp white relay/lightning bolt inside the shield
    bolt = QPolygonF([
        QPointF(cx + s * 0.03, s * 0.31),
        QPointF(cx - s * 0.10, s * 0.52),
        QPointF(cx - s * 0.01, s * 0.52),
        QPointF(cx - s * 0.04, s * 0.70),
        QPointF(cx + s * 0.11, s * 0.47),
        QPointF(cx + s * 0.01, s * 0.47),
    ])
    p.setBrush(QColor("#f8fafc"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawPolygon(bolt)

    p.end()
    return img


def _image_to_png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba.data())


def _write_ico(path: pathlib.Path, sizes: list[int]) -> None:
    png_entries: list[tuple[int, bytes]] = []
    for sz in sizes:
        png_entries.append((sz, _image_to_png_bytes(_render_icon(sz))))

    # ICO header: reserved(2), type=1(2), count(2)
    header = struct.pack("<HHH", 0, 1, len(png_entries))
    offset = 6 + 16 * len(png_entries)
    dir_entries = []
    payloads = []
    for sz, data in png_entries:
        w = 0 if sz >= 256 else sz
        h = 0 if sz >= 256 else sz
        dir_entries.append(struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(data), offset))
        payloads.append(data)
        offset += len(data)

    path.write_bytes(header + b"".join(dir_entries) + b"".join(payloads))


def main() -> None:
    # Ensure Qt offscreen works without a display server
    _app = QGuiApplication.instance() or QGuiApplication([])
    png_path = ROOT / "icon.png"
    ico_path = ROOT / "icon.ico"

    img_256 = _render_icon(256)
    img_256.save(str(png_path), "PNG")
    _write_ico(ico_path, [16, 32, 48, 64, 128, 256])

    print(f"[OK] Generated {png_path} ({png_path.stat().st_size} bytes)")
    print(f"[OK] Generated {ico_path} ({ico_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

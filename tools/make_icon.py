"""Generate the Windows application icon from the in-app vector logo.

Windows picks an icon size that matches the current DPI, so the ``.ico`` file
embeds PNG-compressed images at every common size instead of one 256 px bitmap.
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from clearhear.ui.widgets import app_icon  # noqa: E402

ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)


def _png_bytes(size: int) -> bytes:
    pixmap = app_icon(size).pixmap(size, size)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not pixmap.save(buffer, "PNG"):
        raise RuntimeError(f"could not render the {size}px icon")
    buffer.close()
    return bytes(data.data())


def build_ico(images: list[tuple[int, bytes]]) -> bytes:
    count = len(images)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = bytearray()
    payload = bytearray()

    for size, data in images:
        edge = 0 if size >= 256 else size
        entries += struct.pack(
            "<BBBBHHII",
            edge,
            edge,
            0,
            0,
            1,
            32,
            len(data),
            offset,
        )
        payload += data
        offset += len(data)

    return header + bytes(entries) + bytes(payload)


def main() -> int:
    app = QApplication([])
    target_dir = ROOT / "packaging"
    target_dir.mkdir(parents=True, exist_ok=True)

    images = [(size, _png_bytes(size)) for size in ICON_SIZES]
    ico_path = target_dir / "clearhear.ico"
    ico_path.write_bytes(build_ico(images))

    png_path = ROOT / "docs" / "icon.png"
    png_path.parent.mkdir(parents=True, exist_ok=True)
    png_path.write_bytes(images[-1][1])

    print("wrote", ico_path, f"({ico_path.stat().st_size} bytes, {len(images)} sizes)")
    print("wrote", png_path)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

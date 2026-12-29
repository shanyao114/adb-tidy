"""Generate multi-resolution PNG and Windows ICO files from src/adb_tidy/assets/icon.svg."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "adb_tidy" / "assets"


def render_svg_png_bytes(svg_path: Path, size: int) -> bytes:
    renderer = QSvgRenderer(str(svg_path))
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter)
    painter.end()

    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def write_ico(out_ico: Path, png_entries: list[tuple[int, bytes]]) -> None:
    count = len(png_entries)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    dir_entries = bytearray()
    payload = bytearray()
    for size, data in png_entries:
        dim = 0 if size >= 256 else size
        dir_entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
        payload.extend(data)
        offset += len(data)
    out_ico.write_bytes(header + bytes(dir_entries) + bytes(payload))


def main() -> int:
    app = QGuiApplication(sys.argv[:1])
    _ = app
    svg_path = ASSETS / "icon.svg"
    sizes = [16, 32, 48, 64, 128, 256]
    entries = [(sz, render_svg_png_bytes(svg_path, sz)) for sz in sizes]
    (ASSETS / "icon.png").write_bytes(entries[-1][1])
    write_ico(ASSETS / "icon.ico", entries)
    print(f"Generated {ASSETS / 'icon.png'} and {ASSETS / 'icon.ico'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

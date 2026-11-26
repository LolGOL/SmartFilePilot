from __future__ import annotations

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

ICON_SIZES = (16, 32, 48, 256)
ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT_DIR / "assets" / "app.ico"


def render_icon_image(size: int) -> QImage:
    """Рисует минималистичную тёмную иконку Windows 11 Fluent заданного размера."""
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)

    scale = size / 64.0
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Тёмный скруглённый квадрат #202020 с акцентной рамкой #60CDFF
    painter.setBrush(QColor("#202020"))
    painter.setPen(QPen(QColor("#60CDFF"), max(1.0, 3.0 * scale)))
    painter.drawRoundedRect(
        QRectF(4.0 * scale, 4.0 * scale, 56.0 * scale, 56.0 * scale),
        12.0 * scale,
        12.0 * scale,
    )

    # Акцентный голубой символ папки #60CDFF
    painter.setBrush(QColor("#60CDFF"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(
        QRectF(14.0 * scale, 20.0 * scale, 36.0 * scale, 26.0 * scale),
        4.0 * scale,
        4.0 * scale,
    )
    painter.drawRoundedRect(
        QRectF(14.0 * scale, 15.0 * scale, 16.0 * scale, 8.0 * scale),
        3.0 * scale,
        3.0 * scale,
    )

    # Внутренние линии автопилота #181818
    painter.setBrush(QColor("#181818"))
    painter.drawRoundedRect(
        QRectF(22.0 * scale, 31.0 * scale, 20.0 * scale, max(1.0, 3.0 * scale)),
        1.0 * scale,
        1.0 * scale,
    )
    painter.drawRoundedRect(
        QRectF(26.0 * scale, 26.0 * scale, 12.0 * scale, max(1.0, 3.0 * scale)),
        1.0 * scale,
        1.0 * scale,
    )

    painter.end()
    return image


def image_to_png_bytes(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError("Не удалось закодировать кадр иконки в PNG")
    data = bytes(buffer.data())
    buffer.close()
    return data


def build_multi_size_ico(output_path: Path = DEFAULT_OUTPUT, sizes: tuple[int, ...] = ICON_SIZES) -> Path:
    """Собирает многоразмерный .ico (PNG-фреймы) и сохраняет на диск."""
    frames = [(size, image_to_png_bytes(render_icon_image(size))) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = bytearray()
    payload = bytearray()

    for size, png_data in frames:
        dim = 0 if size >= 256 else size
        entries.extend(
            struct.pack(
                "<BBBBHHII",
                dim,
                dim,
                0,
                0,
                1,
                32,
                len(png_data),
                offset,
            )
        )
        payload.extend(png_data)
        offset += len(png_data)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(header + entries + payload)
    return output_path


if __name__ == "__main__":
    result = build_multi_size_ico()
    print(f"Generated icon: {result}")

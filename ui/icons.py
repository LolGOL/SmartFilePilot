from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

ICON_COLOR_NORMAL = "#CCCCCC"
ICON_COLOR_ACTIVE = "#60CDFF"
ICON_COLOR_DISABLED = "#666666"
ICON_COLOR_DANGER = "#FF8A80"
ICON_COLOR_SUCCESS = "#6CCB5F"

# Все иконки выполнены на сетке 16x16 в стиле Segoe Fluent Icons (stroke 1.3px, currentColor).
_SVG_PATHS: dict[str, str] = {
    "play": (
        '<path d="M5 3.3L12.8 8L5 12.7V3.3Z" '
        'stroke="{c}" stroke-width="1.35" stroke-linejoin="round" fill="none"/>'
    ),
    "pause": (
        '<line x1="5.5" y1="3.5" x2="5.5" y2="12.5" stroke="{c}" stroke-width="1.5" stroke-linecap="round"/>'
        '<line x1="10.5" y1="3.5" x2="10.5" y2="12.5" stroke="{c}" stroke-width="1.5" stroke-linecap="round"/>'
    ),
    "sort": (
        '<path d="M3 4.5H13M4.8 8H11.2M6.8 11.5H9.2" '
        'stroke="{c}" stroke-width="1.35" stroke-linecap="round"/>'
        '<path d="M12.5 9.8L13.1 11.2L14.5 11.8L13.1 12.4L12.5 13.8L11.9 12.4L10.5 11.8L11.9 11.2L12.5 9.8Z" '
        'fill="{c}"/>'
    ),
    "undo": (
        '<path d="M6 4.5L3 7.5L6 10.5" stroke="{c}" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        '<path d="M3.5 7.5H9.8C11.8 7.5 13.2 8.9 13.2 10.7C13.2 12.4 11.8 13.5 10 13.5H7" '
        'stroke="{c}" stroke-width="1.35" stroke-linecap="round" fill="none"/>'
    ),
    "undo_all": (
        '<path d="M5 4L2.2 6.8L5 9.6" stroke="{c}" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        '<path d="M8 4L5.2 6.8L8 9.6" stroke="{c}" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        '<path d="M5.6 6.8H10.5C12.3 6.8 13.6 8.1 13.6 9.9C13.6 11.7 12.3 13 10.5 13H6.5" '
        'stroke="{c}" stroke-width="1.3" stroke-linecap="round" fill="none"/>'
    ),
    "add": (
        '<line x1="8" y1="3" x2="8" y2="13" stroke="{c}" stroke-width="1.4" stroke-linecap="round"/>'
        '<line x1="3" y1="8" x2="13" y2="8" stroke="{c}" stroke-width="1.4" stroke-linecap="round"/>'
    ),
    "search": (
        '<circle cx="7" cy="7" r="4.2" stroke="{c}" stroke-width="1.35" fill="none"/>'
        '<line x1="10.2" y1="10.2" x2="13.5" y2="13.5" stroke="{c}" stroke-width="1.4" stroke-linecap="round"/>'
    ),
    "journal": (
        '<rect x="2.5" y="2.5" width="11" height="11" rx="2" stroke="{c}" stroke-width="1.3" fill="none"/>'
        '<line x1="5" y1="6" x2="11" y2="6" stroke="{c}" stroke-width="1.3" stroke-linecap="round"/>'
        '<line x1="5" y1="8.5" x2="11" y2="8.5" stroke="{c}" stroke-width="1.3" stroke-linecap="round"/>'
        '<line x1="5" y1="11" x2="8.5" y2="11" stroke="{c}" stroke-width="1.3" stroke-linecap="round"/>'
    ),
    "downloads": (
        '<path d="M8 2.5V10" stroke="{c}" stroke-width="1.35" stroke-linecap="round"/>'
        '<path d="M5.2 7.4L8 10.3L10.8 7.4" stroke="{c}" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        '<path d="M3 11.2V12.5C3 13.1 3.4 13.5 4 13.5H12C12.6 13.5 13 13.1 13 12.5V11.2" '
        'stroke="{c}" stroke-width="1.35" stroke-linecap="round" fill="none"/>'
    ),
    "screenshots": (
        '<rect x="2.3" y="3" width="11.4" height="10" rx="1.8" stroke="{c}" stroke-width="1.3" fill="none"/>'
        '<circle cx="5.6" cy="6.2" r="1" fill="{c}"/>'
        '<path d="M3.2 11.4L6.3 8.4L8.6 10.5L10.4 8.9L12.8 11.4" '
        'stroke="{c}" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    ),
    "duplicates": (
        '<rect x="5" y="5" width="8.2" height="8.2" rx="1.6" stroke="{c}" stroke-width="1.3" fill="none"/>'
        '<path d="M10.8 5V3.9C10.8 3.1 10.2 2.5 9.4 2.5H3.9C3.1 2.5 2.5 3.1 2.5 3.9V9.4C2.5 10.2 3.1 10.8 3.9 10.8H5" '
        'stroke="{c}" stroke-width="1.3" stroke-linecap="round" fill="none"/>'
    ),
    "rules": (
        '<line x1="2.5" y1="4.5" x2="13.5" y2="4.5" stroke="{c}" stroke-width="1.3" stroke-linecap="round"/>'
        '<circle cx="6" cy="4.5" r="1.5" fill="#202020" stroke="{c}" stroke-width="1.3"/>'
        '<line x1="2.5" y1="8.2" x2="13.5" y2="8.2" stroke="{c}" stroke-width="1.3" stroke-linecap="round"/>'
        '<circle cx="10.5" cy="8.2" r="1.5" fill="#202020" stroke="{c}" stroke-width="1.3"/>'
        '<line x1="2.5" y1="11.9" x2="13.5" y2="11.9" stroke="{c}" stroke-width="1.3" stroke-linecap="round"/>'
        '<circle cx="7.2" cy="11.9" r="1.5" fill="#202020" stroke="{c}" stroke-width="1.3"/>'
    ),
    "folder": (
        '<path d="M2.3 4.2C2.3 3.5 2.9 3 3.6 3H6.4L7.7 4.4H12.4C13.1 4.4 13.7 5 13.7 5.7V11.8C13.7 12.5 13.1 13 12.4 13H3.6C2.9 13 2.3 12.5 2.3 11.8V4.2Z" '
        'stroke="{c}" stroke-width="1.3" stroke-linejoin="round" fill="none"/>'
    ),
    "folder_open": (
        '<path d="M2.3 4.2C2.3 3.5 2.9 3 3.6 3H6.2L7.4 4.3H12C12.7 4.3 13.2 4.8 13.2 5.5V6.5H4.2L2.3 11.8V4.2Z" '
        'stroke="{c}" stroke-width="1.25" stroke-linejoin="round" fill="none"/>'
        '<path d="M2.4 12.2L4.2 6.8H13.8L12 12.2C11.9 12.7 11.4 13 10.9 13H3.4C2.7 13 2.2 12.7 2.4 12.2Z" '
        'stroke="{c}" stroke-width="1.25" stroke-linejoin="round" fill="none"/>'
    ),
    "trash": (
        '<path d="M3 4.5H13" stroke="{c}" stroke-width="1.3" stroke-linecap="round"/>'
        '<path d="M6 4.5V3.2C6 2.8 6.3 2.5 6.7 2.5H9.3C9.7 2.5 10 2.8 10 3.2V4.5" '
        'stroke="{c}" stroke-width="1.3" fill="none"/>'
        '<path d="M4.3 4.5L5 12.5C5.1 13.1 5.5 13.5 6.1 13.5H9.9C10.5 13.5 10.9 13.1 11 12.5L11.7 4.5" '
        'stroke="{c}" stroke-width="1.3" stroke-linejoin="round" fill="none"/>'
        '<line x1="6.8" y1="6.8" x2="7" y2="11.2" stroke="{c}" stroke-width="1.2" stroke-linecap="round"/>'
        '<line x1="9.2" y1="6.8" x2="9" y2="11.2" stroke="{c}" stroke-width="1.2" stroke-linecap="round"/>'
    ),
    "edit": (
        '<path d="M10.8 2.8L13.2 5.2L5.6 12.8L2.6 13.4L3.2 10.4L10.8 2.8Z" '
        'stroke="{c}" stroke-width="1.3" stroke-linejoin="round" fill="none"/>'
        '<line x1="9.2" y1="4.4" x2="11.6" y2="6.8" stroke="{c}" stroke-width="1.2"/>'
    ),
    "open_file": (
        '<path d="M9 2.5H13.5V7" stroke="{c}" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        '<line x1="13.2" y1="2.8" x2="7.5" y2="8.5" stroke="{c}" stroke-width="1.3" stroke-linecap="round"/>'
        '<path d="M12.5 9.5V12.2C12.5 12.9 11.9 13.5 11.2 13.5H3.8C3.1 13.5 2.5 12.9 2.5 12.2V4.8C2.5 4.1 3.1 3.5 3.8 3.5H6.5" '
        'stroke="{c}" stroke-width="1.3" stroke-linecap="round" fill="none"/>'
    ),
    "explorer": (
        '<path d="M2.3 4.2C2.3 3.5 2.9 3 3.6 3H6.3L7.5 4.3H12.4C13.1 4.3 13.7 4.9 13.7 5.6V11.8C13.7 12.5 13.1 13 12.4 13H3.6C2.9 13 2.3 12.5 2.3 11.8V4.2Z" '
        'stroke="{c}" stroke-width="1.3" stroke-linejoin="round" fill="none"/>'
        '<circle cx="9.8" cy="8.8" r="1.7" stroke="{c}" stroke-width="1.2" fill="none"/>'
        '<line x1="11.1" y1="10.1" x2="12.4" y2="11.4" stroke="{c}" stroke-width="1.2" stroke-linecap="round"/>'
    ),
    "scan": (
        '<path d="M3 5.5V3.5C3 3 3.4 2.6 3.9 2.6H5.8M10.2 2.6H12.1C12.6 2.6 13 3 13 3.5V5.5" '
        'stroke="{c}" stroke-width="1.3" stroke-linecap="round" fill="none"/>'
        '<path d="M3 10.5V12.5C3 13 3.4 13.4 3.9 13.4H5.8M10.2 13.4H12.1C12.6 13.4 13 13 13 12.5V10.5" '
        'stroke="{c}" stroke-width="1.3" stroke-linecap="round" fill="none"/>'
        '<line x1="3.5" y1="8" x2="12.5" y2="8" stroke="{c}" stroke-width="1.4" stroke-linecap="round"/>'
    ),
    "tray": (
        '<path d="M3.5 10.5H12.5" stroke="{c}" stroke-width="1.4" stroke-linecap="round"/>'
        '<path d="M8 3V8.2" stroke="{c}" stroke-width="1.3" stroke-linecap="round"/>'
        '<path d="M5.8 6.2L8 8.4L10.2 6.2" stroke="{c}" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    ),
    "empty_box": (
        '<path d="M2.5 6.2L5 3.2H11L13.5 6.2V12C13.5 12.7 12.9 13.2 12.2 13.2H3.8C3.1 13.2 2.5 12.7 2.5 12V6.2Z" '
        'stroke="{c}" stroke-width="1.25" stroke-linejoin="round" fill="none"/>'
        '<path d="M2.6 6.4H5.7L6.5 8H9.5L10.3 6.4H13.4" stroke="{c}" stroke-width="1.25" stroke-linejoin="round" fill="none"/>'
    ),
}


def render_svg_pixmap(name: str, color: str = ICON_COLOR_NORMAL, size: int = 16, dpr: float = 2.0) -> QPixmap:
    body = _SVG_PATHS.get(name, _SVG_PATHS["journal"]).format(c=color)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">{body}</svg>'
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px_size = max(1, int(round(size * dpr)))
    pixmap = QPixmap(px_size, px_size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, px_size, px_size))
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


@lru_cache(maxsize=256)
def get_icon(
    name: str,
    *,
    normal_color: str = ICON_COLOR_NORMAL,
    active_color: str = ICON_COLOR_ACTIVE,
    disabled_color: str = ICON_COLOR_DISABLED,
    size: int = 16,
    force_color: str | None = None,
) -> QIcon:
    """Создаёт QIcon 16x16 в стиле Segoe Fluent Icons с поддержкой состояний."""
    icon = QIcon()
    normal = force_color or normal_color
    active = force_color or active_color
    pm_normal = render_svg_pixmap(name, normal, size=size)
    pm_active = render_svg_pixmap(name, active, size=size)
    pm_disabled = render_svg_pixmap(name, disabled_color, size=size)

    icon.addPixmap(pm_normal, QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(pm_active, QIcon.Mode.Normal, QIcon.State.On)
    icon.addPixmap(pm_active, QIcon.Mode.Active, QIcon.State.Off)
    icon.addPixmap(pm_active, QIcon.Mode.Selected, QIcon.State.Off)
    icon.addPixmap(pm_active, QIcon.Mode.Selected, QIcon.State.On)
    icon.addPixmap(pm_disabled, QIcon.Mode.Disabled, QIcon.State.Off)
    return icon

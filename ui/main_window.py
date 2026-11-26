from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QFileInfo, QObject, QPoint, QRect, QRectF, QSize, Qt, QThread, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QIcon,
    QImageReader,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFileIconProvider,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QLabel,
)

from core.config import (
    get_default_config_path,
    get_resource_path,
    load_config,
    normalize_ext,
    save_config,
)
from core.duplicates import (
    DuplicateFile,
    DuplicateGroup,
    DuplicateScanResult,
    ScanProgress,
    move_to_duplicates_folder,
    scan_duplicates_with_stats,
    send_to_recycle_bin,
)
from core.history import HistoryManager
from core.organizer import FileOrganizer, OrganizeResult, format_size
from core.watcher import FolderWatcher
from ui.icons import (
    ICON_COLOR_ACTIVE,
    ICON_COLOR_DANGER,
    ICON_COLOR_NORMAL,
    get_icon,
    render_svg_pixmap,
)

IMAGE_PREVIEW_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".ico", ".tif", ".tiff"}

EXPLORER_QSS = """
QMainWindow, QWidget#CentralRoot, QDialog {
    background-color: #181818;
    color: #F3F3F3;
    font-family: "Segoe UI";
    font-size: 9pt;
}

QWidget#TopBar {
    background-color: #202020;
    border-bottom: 1px solid #2F2F2F;
}

QWidget#SideBar {
    background-color: #202020;
    border-right: 1px solid #2F2F2F;
}

QWidget#StatusBar {
    background-color: #202020;
    border-top: 1px solid #2F2F2F;
}

QWidget#SectionHeader {
    background-color: #181818;
    border-bottom: 1px solid #2F2F2F;
}

QWidget#SectionToolbar {
    background-color: #1C1C1C;
    border-bottom: 1px solid #2F2F2F;
}

QFrame#StatusChip {
    background-color: #252525;
    border: 1px solid #2F2F2F;
    border-radius: 8px;
}

QFrame#CategoryCard, QFrame#RuleCard, QFrame#InspectorCard {
    background-color: #252525;
    border: 1px solid #2F2F2F;
    border-radius: 8px;
}

QFrame#CategoryCard:hover, QFrame#RuleCard:hover {
    border-color: #3D3D3D;
    background-color: #282828;
}

QFrame#InspectorPanel {
    background-color: #202020;
    border-left: 1px solid #2F2F2F;
}

QFrame#PreviewBox {
    background-color: #181818;
    border: 1px solid #2F2F2F;
    border-radius: 8px;
}

QPushButton {
    background-color: transparent;
    color: #EAEAEA;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 4px 10px;
    min-height: 24px;
    font-family: "Segoe UI";
    font-size: 9pt;
}

QPushButton:hover {
    background-color: #2D2D2D;
}

QPushButton:pressed {
    background-color: #333333;
}

QPushButton:disabled {
    color: #666666;
}

QPushButton#SecondaryButton {
    background-color: #252525;
    border: 1px solid #2F2F2F;
    color: #EAEAEA;
}

QPushButton#SecondaryButton:hover {
    background-color: #2D2D2D;
    border-color: #3D3D3D;
}

QPushButton#SecondaryButton:pressed {
    background-color: #333333;
}

QPushButton#AccentButton {
    background-color: #252525;
    border: 1px solid #2F2F2F;
    color: #60CDFF;
    font-weight: 600;
}

QPushButton#AccentButton:hover {
    background-color: #2D2D2D;
    border-color: #60CDFF;
}

QPushButton#AccentButton:pressed {
    background-color: #333333;
}

QPushButton#AccentButton:disabled {
    color: #666666;
    border-color: #2A2A2A;
}

QPushButton#DangerButton {
    background-color: #252525;
    border: 1px solid #2F2F2F;
    color: #FF8A80;
    font-weight: 600;
}

QPushButton#DangerButton:hover {
    background-color: #2D2D2D;
    border-color: #FF8A80;
}

QPushButton#DangerButton:pressed {
    background-color: #333333;
}

QPushButton#DangerButton:disabled {
    color: #666666;
    border-color: #2A2A2A;
}

QPushButton#FilterChip {
    background-color: #252525;
    border: 1px solid #2F2F2F;
    border-radius: 6px;
    color: #CCCCCC;
    padding: 3px 10px;
    min-height: 22px;
    font-size: 8.5pt;
}

QPushButton#FilterChip:hover {
    background-color: #2D2D2D;
}

QPushButton#FilterChip:checked {
    background-color: #333333;
    border-color: #60CDFF;
    color: #60CDFF;
    font-weight: 600;
}

QPushButton#TrayMiniBtn {
    padding: 2px 8px;
    min-height: 18px;
    font-size: 8.5pt;
    color: #CCCCCC;
}

QLineEdit, QComboBox {
    background-color: #252525;
    color: #F3F3F3;
    border: 1px solid #2F2F2F;
    border-radius: 6px;
    padding: 3px 9px;
    min-height: 24px;
    selection-background-color: #60CDFF;
    selection-color: #181818;
}

QLineEdit:hover, QComboBox:hover {
    background-color: #2A2A2A;
}

QLineEdit:focus, QComboBox:focus {
    border-color: #2F2F2F;
    border-bottom: 2px solid #60CDFF;
}

QComboBox::drop-down {
    border: none;
    width: 18px;
}

QComboBox QAbstractItemView {
    background-color: #252525;
    color: #F3F3F3;
    border: 1px solid #2F2F2F;
    border-radius: 6px;
    selection-background-color: #333333;
    outline: none;
}

QListWidget#NavList {
    background-color: #202020;
    border: none;
    outline: none;
    padding: 8px 6px;
    font-size: 9.5pt;
}

QListWidget#NavList::item {
    color: #D8D8D8;
    padding: 7px 10px;
    border-radius: 6px;
    margin: 2px 2px;
}

QListWidget#NavList::item:hover {
    background-color: #2D2D2D;
}

QListWidget#NavList::item:selected {
    background-color: #333333;
    color: #60CDFF;
    font-weight: 600;
    border-left: 3px solid #60CDFF;
}

QTableWidget, QTreeWidget {
    background-color: #181818;
    color: #ECECEC;
    border: none;
    outline: none;
    gridline-color: transparent;
    selection-background-color: #333333;
    selection-color: #FFFFFF;
}

QTableWidget::item, QTreeWidget::item {
    padding: 0px 8px;
    border-bottom: 1px solid #222222;
}

QTableWidget::item:hover, QTreeWidget::item:hover {
    background-color: #2D2D2D;
}

QTableWidget::item:selected, QTreeWidget::item:selected {
    background-color: #333333;
    color: #FFFFFF;
}

QHeaderView::section {
    background-color: #181818;
    color: #9E9E9E;
    border: none;
    border-bottom: 1px solid #2F2F2F;
    border-right: 1px solid #242424;
    padding: 5px 8px;
    height: 26px;
    font-weight: 600;
    font-size: 8.5pt;
    text-align: left;
}

QScrollArea {
    background-color: #181818;
    border: none;
}

QWidget#ScrollContainer {
    background-color: #181818;
}

QSplitter::handle {
    background-color: #2F2F2F;
}

QMenu {
    background-color: #252525;
    color: #F3F3F3;
    border: 1px solid #2F2F2F;
    border-radius: 6px;
    padding: 4px;
}

QMenu::item {
    padding: 6px 14px 6px 10px;
    border-radius: 4px;
}

QMenu::item:selected {
    background-color: #333333;
    color: #60CDFF;
}

QMenu::item:disabled {
    color: #666666;
}

QMenu::separator {
    height: 1px;
    background: #2F2F2F;
    margin: 4px 8px;
}

QToolTip {
    background-color: #252525;
    color: #F3F3F3;
    border: 1px solid #2F2F2F;
    border-radius: 6px;
    padding: 4px 8px;
}

QScrollBar:vertical {
    background: #181818;
    width: 6px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #3A3A3A;
    min-height: 24px;
    border-radius: 3px;
}

QScrollBar::handle:vertical:hover {
    background: #555555;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    height: 0px;
    background: none;
}

QScrollBar:horizontal {
    background: #181818;
    height: 6px;
    margin: 0px;
}

QScrollBar::handle:horizontal {
    background: #3A3A3A;
    min-width: 24px;
    border-radius: 3px;
}

QScrollBar::handle:horizontal:hover {
    background: #555555;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    width: 0px;
    background: none;
}

QCheckBox {
    color: #E0E0E0;
    spacing: 7px;
}

QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid #4A4A4A;
    background-color: #252525;
}

QCheckBox::indicator:hover {
    border-color: #60CDFF;
}

QCheckBox::indicator:checked {
    background-color: #60CDFF;
    border-color: #60CDFF;
}

QLabel#MutedLabel {
    color: #9E9E9E;
    font-size: 8.5pt;
}

QLabel#TagChip {
    background-color: #1D1D1D;
    color: #D2D2D2;
    border: 1px solid #2F2F2F;
    border-radius: 4px;
    padding: 2px 7px;
    font-size: 8pt;
}

QWidget#DupProgressPanel {
    background-color: #1F1F1F;
    border-bottom: 1px solid #2D2D2D;
}

QProgressBar#DupProgressBar {
    background-color: #2A2A2A;
    border: 1px solid #353535;
    border-radius: 3px;
    height: 6px;
}

QProgressBar#DupProgressBar::chunk {
    background-color: #60CDFF;
    border-radius: 2px;
}
"""

# Палитра бейджей категорий: (bg_rgba, text_hex, border_rgba)
_CATEGORY_PILL_STYLES: dict[str, tuple[tuple[int, int, int, int], str, tuple[int, int, int, int]]] = {
    "Telegram": ((96, 205, 255, 34), "#60CDFF", (96, 205, 255, 76)),
    "GIF и анимации": ((197, 155, 255, 34), "#C59BFF", (197, 155, 255, 76)),
    "Архивы": ((245, 185, 81, 34), "#F5B951", (245, 185, 81, 76)),
    "Установщики": ((108, 203, 95, 34), "#6CCB5F", (108, 203, 95, 76)),
    "Игры": ((255, 138, 128, 34), "#FF8A80", (255, 138, 128, 76)),
    "Изображения": ((111, 227, 210, 30), "#6FE3D2", (111, 227, 210, 70)),
    "Документы": ((138, 180, 248, 30), "#8AB4F8", (138, 180, 248, 70)),
    "Медиа": ((244, 143, 177, 30), "#F48FB1", (244, 143, 177, 70)),
    "Код и скрипты": ((129, 201, 149, 30), "#81C995", (129, 201, 149, 70)),
    "Прочее": ((176, 176, 176, 28), "#B8B8B8", (176, 176, 176, 62)),
}
_UNDONE_PILL_STYLE = ((130, 130, 130, 22), "#888888", (130, 130, 130, 48))
_DUPLICATE_PILL_STYLE = ((255, 183, 77, 34), "#FFB74D", (255, 183, 77, 78))


def get_category_pill_style(
    category: str,
    *,
    is_game: bool = False,
    is_undone: bool = False,
    is_duplicate: bool = False,
) -> tuple[QColor, QColor, QColor]:
    if is_undone or "[Отменено]" in category:
        bg, fg, br = _UNDONE_PILL_STYLE
    elif is_duplicate or "[Дубликат]" in category:
        bg, fg, br = _DUPLICATE_PILL_STYLE
    elif is_game:
        bg, fg, br = _CATEGORY_PILL_STYLES["Игры"]
    else:
        base_name = category.split(" [", 1)[0].strip()
        if base_name in _CATEGORY_PILL_STYLES:
            bg, fg, br = _CATEGORY_PILL_STYLES[base_name]
        else:
            bg, fg, br = _CATEGORY_PILL_STYLES["Прочее"]
    return QColor(*bg), QColor(fg), QColor(*br)


def format_volume_mb_gb(size_bytes: int) -> str:
    if size_bytes <= 0:
        return "0.0 МБ"
    gb = 1024 ** 3
    mb = 1024 ** 2
    if size_bytes >= gb:
        return f"{size_bytes / gb:.2f} ГБ"
    return f"{size_bytes / mb:.1f} МБ"


def pluralize_files(count: int) -> str:
    n = abs(count) % 100
    n1 = n % 10
    if 11 <= n <= 19:
        word = "файлов"
    elif n1 == 1:
        word = "файл"
    elif 2 <= n1 <= 4:
        word = "файла"
    else:
        word = "файлов"
    return f"{count} {word}"


def format_compact_dest(dest_path_str: str) -> str:
    if not dest_path_str:
        return ""
    dest = Path(dest_path_str)
    parent = dest.parent
    grandparent = parent.parent
    if grandparent != parent and grandparent.name:
        return f"{grandparent.name} → {parent.name}"
    return parent.name or dest_path_str


def open_path_in_os(path: Path) -> None:
    if not path.exists():
        return
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        QDesktopServices.openUrl(path.as_uri())


def reveal_in_explorer(path: Path) -> bool:
    if path.exists():
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            QDesktopServices.openUrl(path.parent.as_uri())
        return True
    if path.parent.exists():
        open_path_in_os(path.parent)
        return True
    return False


def apply_windows_dark_titlebar(hwnd: int) -> None:
    """Включает тёмную шапку окна Windows 11 (#202020) через DwmSetWindowAttribute."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        dwmwa_use_immersive_dark_mode = 20
        dwmwa_border_color = 34
        dwmwa_caption_color = 35
        dwmwa_text_color = 36

        dark_mode = ctypes.c_int(1)
        caption_color = ctypes.c_int(0x00202020)  # COLORREF 0x00BBGGRR
        text_color = ctypes.c_int(0x00F3F3F3)
        border_color = ctypes.c_int(0x002F2F2F)

        dwmapi.DwmSetWindowAttribute(
            hwnd, dwmwa_use_immersive_dark_mode, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode)
        )
        dwmapi.DwmSetWindowAttribute(
            hwnd, dwmwa_caption_color, ctypes.byref(caption_color), ctypes.sizeof(caption_color)
        )
        dwmapi.DwmSetWindowAttribute(
            hwnd, dwmwa_text_color, ctypes.byref(text_color), ctypes.sizeof(text_color)
        )
        dwmapi.DwmSetWindowAttribute(
            hwnd, dwmwa_border_color, ctypes.byref(border_color), ctypes.sizeof(border_color)
        )
    except Exception:
        pass


def build_app_icon() -> QIcon:
    """Загружает фирменную иконку assets/app.ico или рисует векторный fallback."""
    icon_path = get_resource_path(Path("assets") / "app.ico")
    if icon_path.exists():
        icon = QIcon(str(icon_path))
        if not icon.isNull():
            return icon

    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#202020"))
    painter.setPen(QPen(QColor("#60CDFF"), 3))
    painter.drawRoundedRect(4, 4, 56, 56, 12, 12)
    painter.setBrush(QColor("#60CDFF"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(14, 20, 36, 26, 4, 4)
    painter.drawRoundedRect(14, 15, 16, 8, 3, 3)
    painter.setBrush(QColor("#181818"))
    painter.drawRect(22, 31, 20, 3)
    painter.drawRect(26, 26, 12, 3)
    painter.end()
    return QIcon(pixmap)


def configure_compact_table(table: QTableWidget, headers: list[str], row_height: int = 34) -> None:
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setShowGrid(False)
    table.setAlternatingRowColors(False)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    table.setIconSize(QSize(16, 16))
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(row_height)
    table.verticalHeader().setMinimumSectionSize(row_height)
    table.horizontalHeader().setHighlightSections(False)
    table.horizontalHeader().setStretchLastSection(False)
    table.setWordWrap(False)


def clear_layout(layout: QLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item is None:
            continue
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())  # type: ignore[arg-type]


class FlowLayout(QLayout):
    """Адаптивный перенос тегов расширений и ключевых слов по строкам."""

    def __init__(self, parent: QWidget | None = None, h_spacing: int = 6, v_spacing: int = 6) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._h_space = h_spacing
        self._v_space = v_spacing

    def __del__(self) -> None:
        item = self.takeAt(0)
        while item is not None:
            item = self.takeAt(0)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        effective = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = effective.x()
        y = effective.y()
        line_height = 0

        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h_space
            if next_x - self._h_space > effective.right() and line_height > 0:
                x = effective.x()
                y = y + line_height + self._v_space
                next_x = x + hint.width() + self._h_space
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + m.bottom()


class ToggleSwitch(QCheckBox):
    """Тумблер вкл/выкл в стиле Windows 11 Fluent."""

    def __init__(self, checked: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(38, 20)

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, _event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        track_rect = QRectF(1.0, 1.0, rect.width() - 2.0, rect.height() - 2.0)

        if self.isChecked():
            track_color = QColor("#60CDFF") if self.isEnabled() else QColor("#355B6E")
            border_color = track_color
            thumb_color = QColor("#181818")
            thumb_x = rect.width() - 16.0
        else:
            track_color = QColor("#252525")
            border_color = QColor("#5A5A5A") if self.underMouse() else QColor("#454545")
            thumb_color = QColor("#CCCCCC") if self.isEnabled() else QColor("#666666")
            thumb_x = 4.0

        painter.setBrush(track_color)
        painter.setPen(QPen(border_color, 1.2))
        painter.drawRoundedRect(track_rect, 9.0, 9.0)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(thumb_color)
        painter.drawEllipse(QRectF(thumb_x, 4.0, 12.0, 12.0))
        painter.end()


class CategoryBadgeDelegate(QStyledItemDelegate):
    """Отрисовывает категорию как компактную скруглённую плашку (pill)."""

    ROLE_IS_GAME = Qt.ItemDataRole.UserRole + 10
    ROLE_IS_UNDONE = Qt.ItemDataRole.UserRole + 11
    ROLE_IS_DUPLICATE = Qt.ItemDataRole.UserRole + 12

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: Any) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)
        is_hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if is_selected:
            bg_row = QColor("#333333")
        elif is_hovered:
            bg_row = QColor("#2D2D2D")
        else:
            bg_row = QColor("#181818")

        painter.fillRect(option.rect, bg_row)
        painter.setPen(QPen(QColor("#222222"), 1))
        painter.drawLine(
            option.rect.bottomLeft(),
            option.rect.bottomRight(),
        )

        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        if text:
            is_game = bool(index.data(self.ROLE_IS_GAME))
            is_undone = bool(index.data(self.ROLE_IS_UNDONE))
            is_dup = bool(index.data(self.ROLE_IS_DUPLICATE))
            bg_col, fg_col, border_col = get_category_pill_style(
                text,
                is_game=is_game,
                is_undone=is_undone,
                is_duplicate=is_dup,
            )

            font = QFont("Segoe UI", 8)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            fm = QFontMetrics(font)

            max_pill_w = max(40, option.rect.width() - 16)
            avail_text_w = max(20, max_pill_w - 20)
            elided = fm.elidedText(text, Qt.TextElideMode.ElideRight, avail_text_w)
            text_w = fm.horizontalAdvance(elided)
            pill_w = min(max_pill_w, text_w + 20)
            pill_h = 22
            pill_x = option.rect.x() + 8
            pill_y = option.rect.y() + (option.rect.height() - pill_h) / 2.0
            pill_rect = QRectF(pill_x, pill_y, pill_w, pill_h)

            painter.setBrush(bg_col)
            painter.setPen(QPen(border_col, 1.0))
            painter.drawRoundedRect(pill_rect, 10.0, 10.0)

            painter.setPen(fg_col)
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, elided)

        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: Any) -> QSize:
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        font = QFont("Segoe UI", 8)
        font.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(font)
        return QSize(fm.horizontalAdvance(text) + 38, 34)


class _WorkerBridge(QObject):
    file_organized = Signal(object)
    batch_finished = Signal(list)
    error_occurred = Signal(str)


class DuplicateScanWorker(QThread):
    """Фоновый поток для безопасного 3-этапного поиска дубликатов с прогрессом и отменой."""

    progress_changed = Signal(object)
    scan_finished = Signal(object)
    scan_failed = Signal(str)

    def __init__(self, folders: list[Path], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._folders = list(folders)
        self._stop_event = threading.Event()

    def request_stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        try:
            result = scan_duplicates_with_stats(
                self._folders,
                progress_callback=self.progress_changed.emit,
                is_cancelled=self._stop_event.is_set,
                progress_interval_s=0.1,
            )
            self.scan_finished.emit(result)
        except Exception as exc:
            self.scan_failed.emit(str(exc))


class RuleDialog(QDialog):
    """Диалог добавления или редактирования правила сортировки."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        category: str = "",
        extensions: list[str] | None = None,
        keywords: list[str] | None = None,
        lock_category: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Правило сортировки")
        self.setMinimumWidth(420)
        self.setStyleSheet(EXPLORER_QSS)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.category_edit = QLineEdit(category)
        self.category_edit.setPlaceholderText("Например: 3D-модели или Документы")
        self.category_edit.setReadOnly(lock_category)

        self.ext_edit = QLineEdit(", ".join(extensions or []))
        self.ext_edit.setPlaceholderText(".blend, .fbx, .obj")

        self.kw_edit = QLineEdit(", ".join(keywords or []))
        self.kw_edit.setPlaceholderText("invoice, договор, backup")

        form.addRow("Категория:", self.category_edit)
        form.addRow("Расширения:", self.ext_edit)
        form.addRow("Ключевые слова:", self.kw_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_btn.setText("Сохранить")
        ok_btn.setObjectName("AccentButton")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        apply_windows_dark_titlebar(int(self.winId()))

    def get_rule(self) -> tuple[str, list[str], list[str]]:
        category = self.category_edit.text().strip()
        exts = [normalize_ext(p) for p in self.ext_edit.text().split(",") if normalize_ext(p)]
        kws = [p.strip() for p in self.kw_edit.text().split(",") if p.strip()]
        return category, exts, kws


class PrefixRuleDialog(QDialog):
    """Диалог добавления или редактирования правила префикса скриншотов."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        prefix: str = "",
        game_name: str = "",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Префикс скриншотов")
        self.setMinimumWidth(400)
        self.setStyleSheet(EXPLORER_QSS)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.prefix_edit = QLineEdit(prefix)
        self.prefix_edit.setPlaceholderText("Например: RobloxScreenShot")
        self.game_edit = QLineEdit(game_name)
        self.game_edit.setPlaceholderText("Например: Roblox")

        form.addRow("Префикс файла:", self.prefix_edit)
        form.addRow("Папка игры:", self.game_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_btn.setText("Сохранить")
        ok_btn.setObjectName("AccentButton")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        apply_windows_dark_titlebar(int(self.winId()))

    def get_prefix_rule(self) -> tuple[str, str]:
        return self.prefix_edit.text().strip(), self.game_edit.text().strip()


class MainWindow(QMainWindow):
    def __init__(self, config_path: Path | None = None, history_path: Path | None = None) -> None:
        super().__init__()
        self.config_path = config_path or get_default_config_path()
        self.config: dict[str, Any] = load_config(self.config_path)
        self.history = HistoryManager(history_path=history_path)
        self._session_start_index = self.history.total_count()
        self.organizer = FileOrganizer(self.config, self.history)
        self.watcher = FolderWatcher(
            self.organizer,
            on_organized=lambda res: self._bridge.file_organized.emit(res),
            on_error=lambda msg: self._bridge.error_occurred.emit(msg),
        )
        self._bridge = _WorkerBridge()
        self._bridge.file_organized.connect(self._on_file_organized)
        self._bridge.batch_finished.connect(self._on_batch_finished)
        self._bridge.error_occurred.connect(self._on_worker_error)

        self._icon_provider = QFileIconProvider()
        self._file_icon_cache: dict[str, QIcon] = {}
        self._duplicate_groups: list[DuplicateGroup] = []
        self._dup_scan_thread: DuplicateScanWorker | None = None
        self._rules_filter: str = "all"
        self._force_quit = False

        self.app_icon = build_app_icon()
        self.setWindowTitle("Smart File Pilot")
        self.setWindowIcon(self.app_icon)
        self.resize(1260, 720)
        self.setMinimumSize(900, 560)
        self.setFont(QFont("Segoe UI", 9))
        self.setStyleSheet(EXPLORER_QSS)

        self._setup_ui()
        self._setup_tray()
        self._setup_shortcuts()

        self.refresh_all_views()

        if self.config.get("mode", "auto") == "auto":
            self.start_autopilot()
        else:
            self._update_status_bar()

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        apply_windows_dark_titlebar(int(self.winId()))

    def closeEvent(self, event: Any) -> None:
        if not self._force_quit and hasattr(self, "tray_icon") and self.tray_icon.isVisible():
            event.ignore()
            self.hide()
            return
        self.watcher.stop()
        if self._dup_scan_thread is not None and self._dup_scan_thread.isRunning():
            self._dup_scan_thread.request_stop()
            self._dup_scan_thread.wait(2000)
        if hasattr(self, "tray_icon"):
            self.tray_icon.hide()
        super().closeEvent(event)

    def _get_file_icon(self, path_str: str, fallback_name: str = "") -> QIcon:
        p = Path(path_str) if path_str else Path(fallback_name)
        exists = bool(path_str) and p.exists()
        cache_key = str(p) if exists else (p.suffix.lower() or "__generic__")
        cached = self._file_icon_cache.get(cache_key)
        if cached is not None:
            return cached
        info = QFileInfo(str(p))
        icon = self._icon_provider.icon(info)
        if icon.isNull():
            icon = self._icon_provider.icon(QFileIconProvider.IconType.File)
        self._file_icon_cache[cache_key] = icon
        return icon

    def _setup_ui(self) -> None:
        central = QWidget()
        central.setObjectName("CentralRoot")
        self.setCentralWidget(central)

        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Верхняя командная панель (~46 px)
        top_bar = QWidget()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(46)
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(12, 6, 12, 6)
        top_layout.setSpacing(6)

        self.btn_start = QPushButton("Запустить автопилот")
        self.btn_start.setIcon(get_icon("play"))
        self.btn_start.setIconSize(QSize(16, 16))

        self.btn_pause = QPushButton("Пауза")
        self.btn_pause.setIcon(get_icon("pause"))
        self.btn_pause.setIconSize(QSize(16, 16))

        self.btn_sort_now = QPushButton("Разобрать сейчас")
        self.btn_sort_now.setObjectName("AccentButton")
        self.btn_sort_now.setIcon(get_icon("sort", force_color=ICON_COLOR_ACTIVE))
        self.btn_sort_now.setIconSize(QSize(16, 16))

        self.btn_undo = QPushButton("Отменить")
        self.btn_undo.setToolTip("Отменить последнее перемещение (Ctrl+Z)")
        self.btn_undo.setIcon(get_icon("undo"))
        self.btn_undo.setIconSize(QSize(16, 16))

        self.btn_undo_batch = QPushButton("Отменить всё последнее")
        self.btn_undo_batch.setIcon(get_icon("undo_all"))
        self.btn_undo_batch.setIconSize(QSize(16, 16))

        self.btn_add_rule = QPushButton("Правило")
        self.btn_add_rule.setIcon(get_icon("add"))
        self.btn_add_rule.setIconSize(QSize(16, 16))

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Авто при появлении", "auto")
        self.mode_combo.addItem("Только по кнопке", "manual")
        idx = self.mode_combo.findData(self.config.get("mode", "auto"))
        if idx >= 0:
            self.mode_combo.setCurrentIndex(idx)
        self.mode_combo.setFixedWidth(154)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Поиск в журнале...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.addAction(
            get_icon("search"),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self.search_input.setFixedWidth(200)

        self.btn_start.clicked.connect(self.start_autopilot)
        self.btn_pause.clicked.connect(self.pause_autopilot)
        self.btn_sort_now.clicked.connect(self.run_sort_now)
        self.btn_undo.clicked.connect(self.undo_last_action)
        self.btn_undo_batch.clicked.connect(self.undo_last_batch)
        self.btn_add_rule.clicked.connect(lambda: self.open_add_rule_dialog())
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self.search_input.textChanged.connect(self.refresh_journal_table)

        top_layout.addWidget(self.btn_start)
        top_layout.addWidget(self.btn_pause)
        top_layout.addWidget(self.btn_sort_now)
        top_layout.addWidget(self.btn_undo)
        top_layout.addWidget(self.btn_undo_batch)
        top_layout.addWidget(self.btn_add_rule)
        top_layout.addStretch(1)
        top_layout.addWidget(self.mode_combo)
        top_layout.addWidget(self.search_input)
        root_layout.addWidget(top_bar)

        # 2. Центр: левая навигация (210 px) + правая рабочая область с шапкой (~56 px)
        body_layout = QHBoxLayout()
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        side_bar = QWidget()
        side_bar.setObjectName("SideBar")
        side_bar.setFixedWidth(210)
        side_layout = QVBoxLayout(side_bar)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.setSpacing(0)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("NavList")
        self.nav_list.setIconSize(QSize(16, 16))
        nav_entries = [
            ("Мониторинг и журнал", "journal"),
            ("Загрузки", "downloads"),
            ("Скриншоты", "screenshots"),
            ("Дубликаты", "duplicates"),
            ("Правила", "rules"),
        ]
        for title, icon_name in nav_entries:
            item = QListWidgetItem(get_icon(icon_name), title)
            item.setSizeHint(QSize(196, 36))
            self.nav_list.addItem(item)
        self.nav_list.setCurrentRow(0)
        self.nav_list.currentRowChanged.connect(self._on_nav_changed)

        side_layout.addWidget(self.nav_list)
        body_layout.addWidget(side_bar)

        content_col = QWidget()
        content_col_layout = QVBoxLayout(content_col)
        content_col_layout.setContentsMargins(0, 0, 0, 0)
        content_col_layout.setSpacing(0)

        content_col_layout.addWidget(self._build_section_header())

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_journal_page())
        self.stack.addWidget(self._build_downloads_page())
        self.stack.addWidget(self._build_screenshots_page())
        self.stack.addWidget(self._build_duplicates_page())
        self.stack.addWidget(self._build_rules_page())
        content_col_layout.addWidget(self.stack, 1)

        body_layout.addWidget(content_col, 1)
        root_layout.addLayout(body_layout, 1)

        # 3. Нижняя строка состояния (28 px)
        status_bar = QWidget()
        status_bar.setObjectName("StatusBar")
        status_bar.setFixedHeight(28)
        status_layout = QHBoxLayout(status_bar)
        status_layout.setContentsMargins(12, 0, 10, 0)
        status_layout.setSpacing(8)

        self.status_label = QLabel("Элементов обработано: 0 | Мониторинг: остановлен")
        self.status_label.setStyleSheet("color: #B8B8B8; font-size: 8.5pt;")

        self.btn_to_tray = QPushButton("Свернуть в трей")
        self.btn_to_tray.setObjectName("TrayMiniBtn")
        self.btn_to_tray.setIcon(get_icon("tray"))
        self.btn_to_tray.setIconSize(QSize(14, 14))
        self.btn_to_tray.clicked.connect(self.hide_to_tray)

        status_layout.addWidget(self.status_label)
        status_layout.addStretch(1)
        status_layout.addWidget(self.btn_to_tray)
        root_layout.addWidget(status_bar)

    def _build_section_header(self) -> QWidget:
        header = QWidget()
        header.setObjectName("SectionHeader")
        header.setFixedHeight(56)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(10)

        self.section_title_label = QLabel("Мониторинг и журнал")
        title_font = QFont("Segoe UI Semibold", 15)
        self.section_title_label.setFont(title_font)
        self.section_title_label.setStyleSheet("color: #F3F3F3;")
        layout.addWidget(self.section_title_label)
        layout.addStretch(1)

        # Чип 1: Статус автопилота + список активных папок
        self.chip_autopilot = QFrame()
        self.chip_autopilot.setObjectName("StatusChip")
        self.chip_autopilot.setFixedHeight(36)
        ap_lay = QHBoxLayout(self.chip_autopilot)
        ap_lay.setContentsMargins(10, 4, 12, 4)
        ap_lay.setSpacing(8)

        self.autopilot_dot = QLabel()
        self.autopilot_dot.setFixedSize(8, 8)
        self.autopilot_dot.setStyleSheet("background-color: #7A7A7A; border-radius: 4px;")

        ap_text_col = QVBoxLayout()
        ap_text_col.setContentsMargins(0, 0, 0, 0)
        ap_text_col.setSpacing(0)
        self.chip_autopilot_title = QLabel("Автопилот на паузе")
        self.chip_autopilot_title.setStyleSheet("color: #F3F3F3; font-size: 8.5pt; font-weight: 600;")
        self.chip_autopilot_folders = QLabel("Downloads • Screenshots")
        self.chip_autopilot_folders.setStyleSheet("color: #9E9E9E; font-size: 7.5pt;")
        ap_text_col.addWidget(self.chip_autopilot_title)
        ap_text_col.addWidget(self.chip_autopilot_folders)

        ap_lay.addWidget(self.autopilot_dot)
        ap_lay.addLayout(ap_text_col)
        layout.addWidget(self.chip_autopilot)

        # Чип 2: Обработано за сессию
        self.chip_session = QFrame()
        self.chip_session.setObjectName("StatusChip")
        self.chip_session.setFixedHeight(36)
        ses_lay = QVBoxLayout(self.chip_session)
        ses_lay.setContentsMargins(12, 4, 12, 4)
        ses_lay.setSpacing(0)
        ses_cap = QLabel("Обработано за сессию")
        ses_cap.setStyleSheet("color: #9E9E9E; font-size: 7.5pt;")
        self.chip_session_val = QLabel("0 файлов")
        self.chip_session_val.setStyleSheet("color: #F3F3F3; font-size: 9pt; font-weight: 600;")
        ses_lay.addWidget(ses_cap)
        ses_lay.addWidget(self.chip_session_val)
        layout.addWidget(self.chip_session)

        # Чип 3: Перемещено объёма
        self.chip_volume = QFrame()
        self.chip_volume.setObjectName("StatusChip")
        self.chip_volume.setFixedHeight(36)
        vol_lay = QVBoxLayout(self.chip_volume)
        vol_lay.setContentsMargins(12, 4, 12, 4)
        vol_lay.setSpacing(0)
        vol_cap = QLabel("Перемещено объёма")
        vol_cap.setStyleSheet("color: #9E9E9E; font-size: 7.5pt;")
        self.chip_volume_val = QLabel("0.0 МБ")
        self.chip_volume_val.setStyleSheet("color: #60CDFF; font-size: 9pt; font-weight: 600;")
        vol_lay.addWidget(vol_cap)
        vol_lay.addWidget(self.chip_volume_val)
        layout.addWidget(self.chip_volume)

        return header

    def _build_empty_state(self, icon_name: str, title: str, subtitle: str) -> tuple[QWidget, QLabel, QLabel, QLabel]:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(8)
        layout.setContentsMargins(32, 32, 32, 32)

        icon_lbl = QLabel()
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(render_svg_pixmap(icon_name, "#666666", size=40))

        title_lbl = QLabel(title)
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_lbl.setStyleSheet("color: #DCDCDC; font-size: 11pt; font-weight: 600;")

        sub_lbl = QLabel(subtitle)
        sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub_lbl.setWordWrap(True)
        sub_lbl.setMaximumWidth(420)
        sub_lbl.setStyleSheet("color: #8E8E8E; font-size: 9pt;")

        layout.addWidget(icon_lbl)
        layout.addWidget(title_lbl)
        layout.addWidget(sub_lbl)
        return container, icon_lbl, title_lbl, sub_lbl

    def _build_journal_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.journal_stack = QStackedWidget()

        self.journal_table = QTableWidget()
        configure_compact_table(
            self.journal_table,
            ["Имя файла", "Дата и время", "Категория / Игра", "Куда перемещён", "Размер"],
            row_height=34,
        )
        self.journal_table.setMouseTracking(True)
        self.journal_table.setItemDelegateForColumn(2, CategoryBadgeDelegate(self.journal_table))
        self.journal_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.journal_table.customContextMenuRequested.connect(self._show_journal_context_menu)
        self.journal_table.cellDoubleClicked.connect(self._on_journal_double_clicked)

        header = self.journal_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.journal_table.setColumnWidth(0, 250)
        self.journal_table.setColumnWidth(1, 145)
        self.journal_table.setColumnWidth(2, 175)

        empty_widget, self._journal_empty_icon, self._journal_empty_title, self._journal_empty_sub = (
            self._build_empty_state(
                "empty_box",
                "Журнал операций пуст",
                "Новые файлы из отслеживаемых папок появятся здесь сразу после автоматической или ручной сортировки.",
            )
        )

        self.journal_stack.addWidget(self.journal_table)
        self.journal_stack.addWidget(empty_widget)
        layout.addWidget(self.journal_stack)
        return page

    def _build_downloads_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        toolbar = QWidget()
        toolbar.setObjectName("SectionToolbar")
        toolbar.setFixedHeight(44)
        hl = QHBoxLayout(toolbar)
        hl.setContentsMargins(16, 6, 16, 6)
        hl.setSpacing(8)

        self.downloads_status_label = QLabel()
        self.downloads_status_label.setObjectName("MutedLabel")

        btn_open_root = QPushButton("Открыть папку")
        btn_open_root.setObjectName("SecondaryButton")
        btn_open_root.setIcon(get_icon("folder_open"))
        btn_open_root.clicked.connect(lambda: open_path_in_os(Path(self.config.get("downloads_dir", ""))))

        btn_pick = QPushButton("Сменить папку...")
        btn_pick.setObjectName("SecondaryButton")
        btn_pick.setIcon(get_icon("folder"))
        btn_pick.clicked.connect(lambda: self._pick_folder("downloads_dir"))

        btn_sort = QPushButton("Разобрать загрузки")
        btn_sort.setObjectName("AccentButton")
        btn_sort.setIcon(get_icon("sort", force_color=ICON_COLOR_ACTIVE))
        btn_sort.clicked.connect(lambda: self._run_single_sort("downloads"))

        hl.addWidget(self.downloads_status_label, 1)
        hl.addWidget(btn_open_root)
        hl.addWidget(btn_pick)
        hl.addWidget(btn_sort)
        layout.addWidget(toolbar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setObjectName("ScrollContainer")
        self.downloads_grid = QGridLayout(container)
        self.downloads_grid.setContentsMargins(16, 16, 16, 16)
        self.downloads_grid.setSpacing(12)
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)
        return page

    def _build_screenshots_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        toolbar = QWidget()
        toolbar.setObjectName("SectionToolbar")
        toolbar.setFixedHeight(44)
        hl = QHBoxLayout(toolbar)
        hl.setContentsMargins(16, 6, 16, 6)
        hl.setSpacing(8)

        self.screenshots_status_label = QLabel()
        self.screenshots_status_label.setObjectName("MutedLabel")

        btn_open_root = QPushButton("Открыть папку")
        btn_open_root.setObjectName("SecondaryButton")
        btn_open_root.setIcon(get_icon("folder_open"))
        btn_open_root.clicked.connect(lambda: open_path_in_os(Path(self.config.get("screenshots_dir", ""))))

        btn_pick = QPushButton("Сменить папку...")
        btn_pick.setObjectName("SecondaryButton")
        btn_pick.setIcon(get_icon("folder"))
        btn_pick.clicked.connect(lambda: self._pick_folder("screenshots_dir"))

        btn_sort = QPushButton("Разобрать скриншоты")
        btn_sort.setObjectName("AccentButton")
        btn_sort.setIcon(get_icon("sort", force_color=ICON_COLOR_ACTIVE))
        btn_sort.clicked.connect(lambda: self._run_single_sort("screenshots"))

        hl.addWidget(self.screenshots_status_label, 1)
        hl.addWidget(btn_open_root)
        hl.addWidget(btn_pick)
        hl.addWidget(btn_sort)
        layout.addWidget(toolbar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setObjectName("ScrollContainer")
        self.screenshots_grid = QGridLayout(container)
        self.screenshots_grid.setContentsMargins(16, 16, 16, 16)
        self.screenshots_grid.setSpacing(12)
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)
        return page

    def _build_folder_card(
        self,
        *,
        title: str,
        target_dir: Path,
        file_count: int,
        total_bytes: int,
        subtitle: str,
        accent_color: str,
        badge_text: str | None = None,
    ) -> QFrame:
        card = QFrame()
        card.setObjectName("CategoryCard")
        card.setMinimumHeight(124)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)

        # Верхняя строка: иконка папки + название + бейдж количества
        top = QHBoxLayout()
        top.setSpacing(8)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(render_svg_pixmap("folder", accent_color, size=18))
        title_lbl = QLabel(title)
        title_lbl.setStyleSheet("color: #F3F3F3; font-size: 10pt; font-weight: 600;")

        count_badge = QLabel(badge_text or pluralize_files(file_count))
        count_badge.setStyleSheet(
            "background-color: #1D1D1D; color: #CCCCCC; border: 1px solid #2F2F2F; "
            "border-radius: 10px; padding: 2px 8px; font-size: 8pt;"
        )

        top.addWidget(icon_lbl)
        top.addWidget(title_lbl, 1)
        top.addWidget(count_badge)
        lay.addLayout(top)

        # Статистика и мета-описание
        size_lbl = QLabel(f"Размер: {format_size(total_bytes)}" if file_count > 0 else "Папка пуста")
        size_lbl.setStyleSheet(
            f"color: {accent_color if file_count > 0 else '#7E7E7E'}; font-size: 8.5pt; font-weight: 600;"
        )
        lay.addWidget(size_lbl)

        sub_lbl = QLabel(subtitle or "Без дополнительных параметров")
        sub_lbl.setStyleSheet("color: #9E9E9E; font-size: 8pt;")
        sub_lbl.setWordWrap(False)
        sub_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        sub_lbl.setToolTip(subtitle)
        fm = QFontMetrics(sub_lbl.font())
        sub_lbl.setText(fm.elidedText(sub_lbl.text(), Qt.TextElideMode.ElideRight, 220))
        lay.addWidget(sub_lbl)

        lay.addStretch(1)

        # Нижняя кнопка Открыть папку
        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        btn_open = QPushButton("Открыть папку")
        btn_open.setObjectName("SecondaryButton")
        btn_open.setIcon(get_icon("folder_open"))
        btn_open.setIconSize(QSize(15, 15))
        exists = target_dir.exists() and target_dir.is_dir()
        btn_open.setEnabled(exists)
        btn_open.setToolTip(str(target_dir) if exists else f"Папка появится после первых файлов: {target_dir}")
        btn_open.clicked.connect(lambda _checked=False, p=target_dir: open_path_in_os(p))
        bottom.addStretch(1)
        bottom.addWidget(btn_open)
        lay.addLayout(bottom)

        return card

    def _build_duplicates_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        toolbar = QWidget()
        toolbar.setObjectName("SectionToolbar")
        toolbar.setFixedHeight(44)
        hl = QHBoxLayout(toolbar)
        hl.setContentsMargins(16, 6, 16, 6)
        hl.setSpacing(10)

        self.chk_dup_downloads = QCheckBox("Загрузки")
        self.chk_dup_downloads.setChecked(True)
        self.chk_dup_screenshots = QCheckBox("Скриншоты")
        self.chk_dup_screenshots.setChecked(True)
        self.custom_dup_dir: Path | None = None

        self.btn_dup_custom = QPushButton("Добавить папку...")
        self.btn_dup_custom.setObjectName("SecondaryButton")
        self.btn_dup_custom.setIcon(get_icon("folder"))
        self.btn_dup_custom.clicked.connect(self._pick_custom_dup_folder)

        self.btn_dup_scan = QPushButton("Сканировать SHA-256")
        self.btn_dup_scan.setObjectName("AccentButton")
        self.btn_dup_scan.setIcon(get_icon("scan", force_color=ICON_COLOR_ACTIVE))
        self.btn_dup_scan.clicked.connect(self.start_duplicate_scan)

        self.dup_summary_label = QLabel("Готово к сканированию")
        self.dup_summary_label.setObjectName("MutedLabel")

        hl.addWidget(self.chk_dup_downloads)
        hl.addWidget(self.chk_dup_screenshots)
        hl.addWidget(self.btn_dup_custom)
        hl.addWidget(self.btn_dup_scan)
        hl.addStretch(1)
        hl.addWidget(self.dup_summary_label)
        layout.addWidget(toolbar)

        self.dup_progress_panel = QWidget()
        self.dup_progress_panel.setObjectName("DupProgressPanel")
        self.dup_progress_panel.setVisible(False)
        prog_lay = QVBoxLayout(self.dup_progress_panel)
        prog_lay.setContentsMargins(16, 6, 16, 8)
        prog_lay.setSpacing(4)

        self.dup_progress_detail = QLabel("")
        self.dup_progress_detail.setObjectName("MutedLabel")
        self.dup_progress_bar = QProgressBar()
        self.dup_progress_bar.setObjectName("DupProgressBar")
        self.dup_progress_bar.setTextVisible(False)
        self.dup_progress_bar.setFixedHeight(6)
        self.dup_progress_bar.setRange(0, 0)

        prog_lay.addWidget(self.dup_progress_detail)
        prog_lay.addWidget(self.dup_progress_bar)
        layout.addWidget(self.dup_progress_panel)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(1)

        # Левая панель: дерево групп дубликатов
        self.dup_left_stack = QStackedWidget()

        self.dup_tree = QTreeWidget()
        self.dup_tree.setColumnCount(3)
        self.dup_tree.setHeaderLabels(["Группа / Файл", "Роль", "Размер"])
        self.dup_tree.setIndentation(18)
        self.dup_tree.setIconSize(QSize(16, 16))
        self.dup_tree.setUniformRowHeights(True)
        self.dup_tree.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        hdr = self.dup_tree.header()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.dup_tree.currentItemChanged.connect(self._on_dup_tree_current_changed)
        self.dup_tree.itemChanged.connect(self._on_dup_tree_item_changed)
        self.dup_tree.itemDoubleClicked.connect(self._on_dup_tree_double_clicked)

        dup_empty, self._dup_empty_icon, self._dup_empty_title, self._dup_empty_sub = (
            self._build_empty_state(
                "duplicates",
                "Дубликаты ещё не искались",
                "Выберите нужные папки сверху и нажмите «Сканировать SHA-256» для побайтового поиска совпадений.",
            )
        )
        self.dup_left_stack.addWidget(self.dup_tree)
        self.dup_left_stack.addWidget(dup_empty)
        self.dup_left_stack.setCurrentIndex(1)

        # Правая панель: инспектор файла
        inspector = QFrame()
        inspector.setObjectName("InspectorPanel")
        inspector.setMinimumWidth(300)
        inspector.setMaximumWidth(380)
        insp_lay = QVBoxLayout(inspector)
        insp_lay.setContentsMargins(14, 14, 14, 14)
        insp_lay.setSpacing(10)

        insp_header = QLabel("Инспектор файла")
        insp_header.setStyleSheet("color: #F3F3F3; font-size: 10pt; font-weight: 600;")
        insp_lay.addWidget(insp_header)

        self.dup_preview_box = QFrame()
        self.dup_preview_box.setObjectName("PreviewBox")
        self.dup_preview_box.setFixedHeight(176)
        pv_lay = QVBoxLayout(self.dup_preview_box)
        pv_lay.setContentsMargins(8, 8, 8, 8)
        pv_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.dup_preview_label = QLabel("Выберите файл в дереве")
        self.dup_preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dup_preview_label.setStyleSheet("color: #7E7E7E; font-size: 8.5pt;")
        pv_lay.addWidget(self.dup_preview_label)
        insp_lay.addWidget(self.dup_preview_box)

        self.dup_insp_filename = QLabel("Файл не выбран")
        self.dup_insp_filename.setWordWrap(True)
        self.dup_insp_filename.setStyleSheet("color: #F3F3F3; font-size: 9.5pt; font-weight: 600;")
        insp_lay.addWidget(self.dup_insp_filename)

        self.dup_insp_path = QLabel("")
        self.dup_insp_path.setWordWrap(True)
        self.dup_insp_path.setStyleSheet("color: #8E8E8E; font-size: 8pt;")
        insp_lay.addWidget(self.dup_insp_path)

        meta_card = QFrame()
        meta_card.setObjectName("InspectorCard")
        meta_form = QFormLayout(meta_card)
        meta_form.setContentsMargins(10, 10, 10, 10)
        meta_form.setSpacing(6)

        self.dup_meta_role = QLabel("—")
        self.dup_meta_size = QLabel("—")
        self.dup_meta_res = QLabel("—")
        self.dup_meta_mtime = QLabel("—")
        self.dup_meta_hash = QLabel("—")
        self.dup_meta_hash.setStyleSheet("color: #CCCCCC; font-family: Consolas, monospace; font-size: 8pt;")
        self.dup_meta_hash.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        for cap, val_lbl in (
            ("Роль:", self.dup_meta_role),
            ("Размер:", self.dup_meta_size),
            ("Разрешение:", self.dup_meta_res),
            ("Изменён:", self.dup_meta_mtime),
            ("SHA-256:", self.dup_meta_hash),
        ):
            cap_lbl = QLabel(cap)
            cap_lbl.setStyleSheet("color: #9E9E9E; font-size: 8pt;")
            if val_lbl is not self.dup_meta_hash:
                val_lbl.setStyleSheet("color: #EAEAEA; font-size: 8.5pt;")
            meta_form.addRow(cap_lbl, val_lbl)

        insp_lay.addWidget(meta_card)
        insp_lay.addStretch(1)

        self.dup_selected_info = QLabel("Выбрано копий: 0")
        self.dup_selected_info.setStyleSheet("color: #B8B8B8; font-size: 8.5pt;")
        insp_lay.addWidget(self.dup_selected_info)

        self.btn_dup_trash = QPushButton("Удалить выбранные в Корзину")
        self.btn_dup_trash.setObjectName("DangerButton")
        self.btn_dup_trash.setIcon(get_icon("trash", force_color=ICON_COLOR_DANGER))
        self.btn_dup_trash.setEnabled(False)
        self.btn_dup_trash.clicked.connect(lambda: self._delete_selected_duplicates(to_recycle=True))
        insp_lay.addWidget(self.btn_dup_trash)

        self.btn_dup_folder = QPushButton("Переместить в _Дубликаты")
        self.btn_dup_folder.setObjectName("SecondaryButton")
        self.btn_dup_folder.setIcon(get_icon("folder"))
        self.btn_dup_folder.setEnabled(False)
        self.btn_dup_folder.clicked.connect(lambda: self._delete_selected_duplicates(to_recycle=False))
        insp_lay.addWidget(self.btn_dup_folder)

        splitter.addWidget(self.dup_left_stack)
        splitter.addWidget(inspector)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([800, 320])

        layout.addWidget(splitter, 1)
        return page

    def _build_rules_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        toolbar = QWidget()
        toolbar.setObjectName("SectionToolbar")
        toolbar.setFixedHeight(44)
        hl = QHBoxLayout(toolbar)
        hl.setContentsMargins(16, 6, 16, 6)
        hl.setSpacing(6)

        self._rules_filter_buttons: dict[str, QPushButton] = {}
        for key, title in (
            ("all", "Все"),
            ("custom", "Пользовательские"),
            ("base", "Категории"),
            ("prefixes", "Префиксы игр"),
        ):
            btn = QPushButton(title)
            btn.setObjectName("FilterChip")
            btn.setCheckable(True)
            btn.setChecked(key == "all")
            btn.clicked.connect(lambda _c=False, k=key: self._set_rules_filter(k))
            self._rules_filter_buttons[key] = btn
            hl.addWidget(btn)

        hl.addStretch(1)

        btn_add_prefix = QPushButton("+ Префикс игры")
        btn_add_prefix.setObjectName("SecondaryButton")
        btn_add_prefix.setIcon(get_icon("screenshots"))
        btn_add_prefix.clicked.connect(self.open_add_prefix_dialog)

        btn_add = QPushButton("Новое правило")
        btn_add.setObjectName("AccentButton")
        btn_add.setIcon(get_icon("add", force_color=ICON_COLOR_ACTIVE))
        btn_add.clicked.connect(lambda: self.open_add_rule_dialog())

        hl.addWidget(btn_add_prefix)
        hl.addWidget(btn_add)
        layout.addWidget(toolbar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setObjectName("ScrollContainer")
        self.rules_list_layout = QVBoxLayout(container)
        self.rules_list_layout.setContentsMargins(16, 14, 16, 16)
        self.rules_list_layout.setSpacing(8)
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)
        return page

    def _set_rules_filter(self, key: str) -> None:
        self._rules_filter = key
        for btn_key, btn in self._rules_filter_buttons.items():
            btn.setChecked(btn_key == key)
        self.refresh_rules_table()

    def _build_rule_card(
        self,
        *,
        title: str,
        type_label: str,
        tags: list[str],
        enabled: bool,
        is_game: bool,
        can_delete: bool,
        on_toggle: Callable[[bool], None],
        on_edit: Callable[[], None],
        on_delete: Callable[[], None] | None = None,
    ) -> QFrame:
        card = QFrame()
        card.setObjectName("RuleCard")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        main_row = QHBoxLayout(card)
        main_row.setContentsMargins(14, 10, 14, 10)
        main_row.setSpacing(14)

        toggle = ToggleSwitch(checked=enabled)
        toggle.toggled.connect(on_toggle)
        main_row.addWidget(toggle, 0, Qt.AlignmentFlag.AlignTop)

        center = QVBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.setSpacing(6)

        header_row = QHBoxLayout()
        header_row.setSpacing(8)

        bg_col, fg_col, br_col = get_category_pill_style(title, is_game=is_game, is_undone=not enabled)
        badge = QLabel(title)
        badge.setStyleSheet(
            f"background-color: rgba({bg_col.red()}, {bg_col.green()}, {bg_col.blue()}, {bg_col.alpha()});"
            f"color: {fg_col.name()};"
            f"border: 1px solid rgba({br_col.red()}, {br_col.green()}, {br_col.blue()}, {br_col.alpha()});"
            "border-radius: 10px; padding: 2px 10px; font-size: 8.5pt; font-weight: 600;"
        )

        type_lbl = QLabel(type_label)
        type_lbl.setStyleSheet("color: #8E8E8E; font-size: 8pt;")

        header_row.addWidget(badge)
        header_row.addWidget(type_lbl)
        if not enabled:
            off_lbl = QLabel("Отключено")
            off_lbl.setStyleSheet("color: #7A7A7A; font-size: 8pt;")
            header_row.addWidget(off_lbl)
        header_row.addStretch(1)
        center.addLayout(header_row)

        tags_wrap = QWidget()
        flow = FlowLayout(tags_wrap, h_spacing=6, v_spacing=5)
        flow.setContentsMargins(0, 0, 0, 0)
        if tags:
            visible_tags = tags[:18]
            for tag_text in visible_tags:
                chip = QLabel(tag_text)
                chip.setObjectName("TagChip")
                flow.addWidget(chip)
            if len(tags) > 18:
                more = QLabel(f"+{len(tags) - 18}")
                more.setObjectName("TagChip")
                more.setToolTip(", ".join(tags[18:]))
                flow.addWidget(more)
        else:
            empty_tag = QLabel("Нет расширений или ключевых слов")
            empty_tag.setStyleSheet("color: #777777; font-size: 8pt;")
            flow.addWidget(empty_tag)
        center.addWidget(tags_wrap)

        main_row.addLayout(center, 1)

        actions = QHBoxLayout()
        actions.setSpacing(4)
        btn_edit = QPushButton()
        btn_edit.setObjectName("SecondaryButton")
        btn_edit.setToolTip("Редактировать правило")
        btn_edit.setIcon(get_icon("edit"))
        btn_edit.setFixedSize(30, 28)
        btn_edit.clicked.connect(on_edit)
        actions.addWidget(btn_edit)

        btn_del = QPushButton()
        btn_del.setObjectName("DangerButton")
        btn_del.setIcon(get_icon("trash", force_color=ICON_COLOR_DANGER if can_delete else "#666666"))
        btn_del.setFixedSize(30, 28)
        btn_del.setEnabled(can_delete and on_delete is not None)
        btn_del.setToolTip(
            "Удалить правило" if can_delete else "Базовые категории можно отключать тумблером, но не удалять"
        )
        if can_delete and on_delete is not None:
            btn_del.clicked.connect(on_delete)
        actions.addWidget(btn_del)

        main_row.addLayout(actions, 0)
        return card

    def _setup_tray(self) -> None:
        self.tray_icon = QSystemTrayIcon(self.app_icon, self)
        self.tray_icon.setToolTip("Smart File Pilot")

        menu = QMenu()
        menu.setStyleSheet(EXPLORER_QSS)
        act_open = QAction("Открыть Smart File Pilot", self)
        act_open.triggered.connect(self.restore_from_tray)
        act_toggle = QAction("Запустить / Пауза", self)
        act_toggle.triggered.connect(self._toggle_autopilot_from_tray)
        act_sort = QAction("Разобрать сейчас", self)
        act_sort.triggered.connect(self.run_sort_now)
        act_quit = QAction("Выход", self)
        act_quit.triggered.connect(self.quit_app)

        menu.addAction(act_open)
        menu.addAction(act_toggle)
        menu.addAction(act_sort)
        menu.addSeparator()
        menu.addAction(act_quit)

        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.show()

    def _setup_shortcuts(self) -> None:
        undo_shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        undo_shortcut.activated.connect(self.undo_last_action)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self.restore_from_tray()

    def hide_to_tray(self) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.show()
            self.hide()
        else:
            self.showMinimized()

    def restore_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def quit_app(self) -> None:
        self._force_quit = True
        self.close()
        QApplication.quit()

    def _toggle_autopilot_from_tray(self) -> None:
        if self.watcher.is_running:
            self.pause_autopilot()
        else:
            self.start_autopilot()

    def _on_nav_changed(self, row: int) -> None:
        titles = [
            "Мониторинг и журнал",
            "Загрузки",
            "Скриншоты",
            "Дубликаты",
            "Правила",
        ]
        if 0 <= row < self.stack.count():
            self.stack.setCurrentIndex(row)
            self.section_title_label.setText(titles[row])
        if row == 1:
            self.refresh_downloads_view()
        elif row == 2:
            self.refresh_screenshots_view()
        elif row == 4:
            self.refresh_rules_table()

    def _on_mode_changed(self) -> None:
        mode = self.mode_combo.currentData()
        self.config["mode"] = mode
        save_config(self.config, self.config_path)
        if mode == "manual":
            self.watcher.pause()
        else:
            self.watcher.start()
        self._update_status_bar()

    def start_autopilot(self) -> None:
        self.config["mode"] = "auto"
        idx = self.mode_combo.findData("auto")
        if idx >= 0 and self.mode_combo.currentIndex() != idx:
            self.mode_combo.blockSignals(True)
            self.mode_combo.setCurrentIndex(idx)
            self.mode_combo.blockSignals(False)
        save_config(self.config, self.config_path)
        self.watcher.start()
        self._update_status_bar()

    def pause_autopilot(self) -> None:
        self.watcher.pause()
        self._update_status_bar()

    def run_sort_now(self) -> None:
        self.btn_sort_now.setEnabled(False)

        def _task() -> None:
            try:
                results = self.organizer.organize_all()
                self._bridge.batch_finished.emit(results)
            except Exception as exc:
                self._bridge.error_occurred.emit(str(exc))

        threading.Thread(target=_task, daemon=True).start()

    def _run_single_sort(self, kind: str) -> None:
        folder_key = "downloads_dir" if kind == "downloads" else "screenshots_dir"
        folder = Path(self.config.get(folder_key, ""))

        def _task() -> None:
            try:
                results = self.organizer.organize_folder(folder, kind)  # type: ignore[arg-type]
                self._bridge.batch_finished.emit(results)
            except Exception as exc:
                self._bridge.error_occurred.emit(str(exc))

        threading.Thread(target=_task, daemon=True).start()

    def undo_last_action(self) -> None:
        entry = self.history.undo_last()
        if entry is None:
            self.status_label.setText(
                f"Элементов обработано: {self.history.processed_count()} | Нет операций для отката"
            )
            return
        self.watcher.ignore_temporarily(Path(entry.source_path), seconds=4.0)
        self.refresh_all_views()

    def undo_last_batch(self) -> None:
        entries = self.history.undo_batch()
        if not entries:
            self.status_label.setText(
                f"Элементов обработано: {self.history.processed_count()} | Нет операций для отката"
            )
            return
        for entry in entries:
            self.watcher.ignore_temporarily(Path(entry.source_path), seconds=4.0)
        self.refresh_all_views()
        self.status_label.setText(
            f"Элементов обработано: {self.history.processed_count()} | Отменено файлов: {len(entries)}"
        )

    def _undo_specific_entry(self, entry_id: str) -> None:
        entry = self.history.undo_entry(entry_id)
        if entry is None:
            self.status_label.setText("Операция уже отменена или недоступна для отката")
            return
        self.watcher.ignore_temporarily(Path(entry.source_path), seconds=4.0)
        self.refresh_all_views()
        self.status_label.setText(f"Откачено: {entry.file_name} → {entry.source_path}")

    def open_add_rule_dialog(self, default_ext: str = "") -> None:
        exts = [normalize_ext(default_ext)] if default_ext else []
        dlg = RuleDialog(self, extensions=[e for e in exts if e])
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        category, parsed_exts, kws = dlg.get_rule()
        if not category or (not parsed_exts and not kws):
            QMessageBox.warning(self, "Правило", "Укажите категорию и хотя бы одно расширение или ключевое слово.")
            return

        custom_rules: list[dict[str, Any]] = self.config.setdefault("custom_rules", [])
        custom_rules.append(
            {
                "name": category,
                "category": category,
                "extensions": parsed_exts,
                "keywords": kws,
                "enabled": True,
            }
        )
        save_config(self.config, self.config_path)
        self.organizer.update_config(self.config)
        self.refresh_rules_table()
        self.refresh_downloads_view()

    def open_add_prefix_dialog(self) -> None:
        dlg = PrefixRuleDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        prefix, game_name = dlg.get_prefix_rule()
        if not prefix or not game_name:
            QMessageBox.warning(self, "Префикс", "Укажите и префикс файла, и название игры.")
            return
        prefixes: dict[str, str] = self.config.setdefault("screenshot_prefixes", {})
        prefixes[prefix] = game_name
        save_config(self.config, self.config_path)
        self.organizer.update_config(self.config)
        self.refresh_rules_table()
        self.refresh_screenshots_view()

    def _edit_base_category(self, category: str) -> None:
        spec = self.config.get("categories", {}).get(category, {})
        dlg = RuleDialog(
            self,
            category=category,
            extensions=spec.get("extensions", []),
            keywords=spec.get("keywords", []),
            lock_category=True,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        _, exts, kws = dlg.get_rule()
        self.config["categories"][category] = {
            "extensions": exts,
            "keywords": kws,
            "enabled": spec.get("enabled", True),
        }
        save_config(self.config, self.config_path)
        self.organizer.update_config(self.config)
        self.refresh_rules_table()
        self.refresh_downloads_view()

    def _toggle_base_category(self, category: str, enabled: bool) -> None:
        categories = self.config.setdefault("categories", {})
        if category in categories:
            categories[category]["enabled"] = enabled
            save_config(self.config, self.config_path)
            self.organizer.update_config(self.config)
            self.refresh_rules_table()

    def _edit_custom_rule(self, idx: int) -> None:
        custom_rules = self.config.get("custom_rules", [])
        if not (0 <= idx < len(custom_rules)):
            return
        rule = custom_rules[idx]
        dlg = RuleDialog(
            self,
            category=str(rule.get("category", "")),
            extensions=rule.get("extensions", []),
            keywords=rule.get("keywords", []),
            lock_category=False,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        new_cat, exts, kws = dlg.get_rule()
        if not new_cat:
            return
        custom_rules[idx] = {
            "name": new_cat,
            "category": new_cat,
            "extensions": exts,
            "keywords": kws,
            "enabled": rule.get("enabled", True),
        }
        save_config(self.config, self.config_path)
        self.organizer.update_config(self.config)
        self.refresh_rules_table()
        self.refresh_downloads_view()

    def _toggle_custom_rule(self, idx: int, enabled: bool) -> None:
        custom_rules = self.config.get("custom_rules", [])
        if 0 <= idx < len(custom_rules):
            custom_rules[idx]["enabled"] = enabled
            save_config(self.config, self.config_path)
            self.organizer.update_config(self.config)
            self.refresh_rules_table()

    def _delete_custom_rule(self, idx: int) -> None:
        custom_rules = self.config.get("custom_rules", [])
        if 0 <= idx < len(custom_rules):
            custom_rules.pop(idx)
            save_config(self.config, self.config_path)
            self.organizer.update_config(self.config)
            self.refresh_rules_table()
            self.refresh_downloads_view()

    def _edit_prefix_rule(self, old_prefix: str) -> None:
        prefixes: dict[str, str] = self.config.get("screenshot_prefixes", {})
        if old_prefix not in prefixes:
            return
        dlg = PrefixRuleDialog(self, prefix=old_prefix, game_name=prefixes[old_prefix])
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        new_prefix, new_game = dlg.get_prefix_rule()
        if not new_prefix or not new_game:
            return
        if new_prefix != old_prefix:
            prefixes.pop(old_prefix, None)
        prefixes[new_prefix] = new_game
        save_config(self.config, self.config_path)
        self.organizer.update_config(self.config)
        self.refresh_rules_table()
        self.refresh_screenshots_view()

    def _toggle_prefix_rule(self, prefix: str, enabled: bool) -> None:
        disabled = [str(p) for p in self.config.get("disabled_screenshot_prefixes", [])]
        lower_map = {p.lower(): p for p in disabled}
        if enabled:
            disabled = [p for p in disabled if p.lower() != prefix.lower()]
        elif prefix.lower() not in lower_map:
            disabled.append(prefix)
        self.config["disabled_screenshot_prefixes"] = disabled
        save_config(self.config, self.config_path)
        self.organizer.update_config(self.config)
        self.refresh_rules_table()

    def _delete_prefix_rule(self, prefix: str) -> None:
        prefixes: dict[str, str] = self.config.get("screenshot_prefixes", {})
        if prefix in prefixes:
            prefixes.pop(prefix, None)
            disabled = [
                p for p in self.config.get("disabled_screenshot_prefixes", [])
                if str(p).lower() != prefix.lower()
            ]
            self.config["disabled_screenshot_prefixes"] = disabled
            save_config(self.config, self.config_path)
            self.organizer.update_config(self.config)
            self.refresh_rules_table()
            self.refresh_screenshots_view()

    def _pick_folder(self, config_key: str) -> None:
        current = str(self.config.get(config_key, ""))
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку", current)
        if not chosen:
            return
        self.config[config_key] = chosen
        save_config(self.config, self.config_path)
        self.organizer.update_config(self.config)
        self.watcher.restart()
        self.refresh_all_views()

    def _pick_custom_dup_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Папка для поиска дубликатов")
        if chosen:
            self.custom_dup_dir = Path(chosen)
            self.btn_dup_custom.setText(f"Папка: {self.custom_dup_dir.name}")

    def _set_dup_scanning_state(self, scanning: bool) -> None:
        self.chk_dup_downloads.setEnabled(not scanning)
        self.chk_dup_screenshots.setEnabled(not scanning)
        self.btn_dup_custom.setEnabled(not scanning)
        self.dup_progress_panel.setVisible(scanning)

        if scanning:
            self.btn_dup_scan.setEnabled(True)
            self.btn_dup_scan.setText("Остановить скан")
            self.btn_dup_scan.setObjectName("DangerButton")
            self.btn_dup_scan.setIcon(get_icon("pause", force_color=ICON_COLOR_DANGER))
            self.btn_dup_trash.setEnabled(False)
            self.btn_dup_folder.setEnabled(False)
            self.dup_progress_bar.setRange(0, 0)
            self.dup_progress_detail.setText("Подготовка к сканированию...")
        else:
            self.btn_dup_scan.setEnabled(True)
            self.btn_dup_scan.setText("Сканировать SHA-256")
            self.btn_dup_scan.setObjectName("AccentButton")
            self.btn_dup_scan.setIcon(get_icon("scan", force_color=ICON_COLOR_ACTIVE))
            self._update_dup_selection_counter()

        self.btn_dup_scan.style().unpolish(self.btn_dup_scan)
        self.btn_dup_scan.style().polish(self.btn_dup_scan)

    @staticmethod
    def _compact_dir_text(path_str: str, max_len: int = 84) -> str:
        if len(path_str) <= max_len:
            return path_str
        return f"…{path_str[-(max_len - 1):]}"

    def start_duplicate_scan(self) -> None:
        if self._dup_scan_thread is not None and self._dup_scan_thread.isRunning():
            self.stop_duplicate_scan()
            return

        folders: list[Path] = []
        if self.chk_dup_downloads.isChecked():
            folders.append(Path(self.config.get("downloads_dir", "")))
        if self.chk_dup_screenshots.isChecked():
            folders.append(Path(self.config.get("screenshots_dir", "")))
        if self.custom_dup_dir:
            folders.append(self.custom_dup_dir)

        if not folders:
            self.dup_summary_label.setText("Выберите хотя бы одну папку")
            return

        self._set_dup_scanning_state(True)
        self.dup_summary_label.setText("Этап 1/3: Сканирование файлов • Проверено: 0")

        worker = DuplicateScanWorker(folders, self)
        worker.progress_changed.connect(self._on_duplicate_scan_progress)
        worker.scan_finished.connect(self._on_duplicate_scan_finished)
        worker.scan_failed.connect(self._on_duplicate_scan_failed)
        worker.finished.connect(worker.deleteLater)
        self._dup_scan_thread = worker
        worker.start()

    def stop_duplicate_scan(self) -> None:
        if self._dup_scan_thread is not None and self._dup_scan_thread.isRunning():
            self._dup_scan_thread.request_stop()
            self.btn_dup_scan.setEnabled(False)
            self.btn_dup_scan.setText("Остановка...")
            self.dup_summary_label.setText("Остановка сканирования...")
            self.dup_progress_detail.setText("Завершение текущей операции...")

    def _on_duplicate_scan_progress(self, progress: ScanProgress) -> None:
        if progress.percent < 0:
            if self.dup_progress_bar.maximum() != 0:
                self.dup_progress_bar.setRange(0, 0)
        else:
            if self.dup_progress_bar.maximum() != 100:
                self.dup_progress_bar.setRange(0, 100)
            self.dup_progress_bar.setValue(max(0, min(100, progress.percent)))

        if progress.total_files > 0:
            self.dup_summary_label.setText(
                f"{progress.stage_label} • {progress.checked_files}/{progress.total_files} ({progress.percent}%)"
            )
        else:
            self.dup_summary_label.setText(
                f"{progress.stage_label} • Проверено: {progress.checked_files}"
            )

        dir_part = (
            f"Папка: {self._compact_dir_text(progress.current_dir)}"
            if progress.current_dir
            else progress.stage_label
        )
        skipped_total = progress.skipped_files + progress.skipped_system
        if skipped_total > 0:
            dir_part = f"{dir_part} • Пропущено: {skipped_total}"
        self.dup_progress_detail.setText(dir_part)

    def _on_duplicate_scan_finished(self, result: DuplicateScanResult) -> None:
        self._dup_scan_thread = None
        self._duplicate_groups = result.groups
        self._populate_duplicates_tree()
        self._set_dup_scanning_state(False)

        free_bytes = sum(g.size * (len(g.files) - 1) for g in result.groups)
        skipped_total = result.skipped_files + result.skipped_system

        if result.cancelled:
            self.dup_summary_label.setText(
                f"Сканирование остановлено • Проверено файлов: {result.checked_files} • "
                f"Пропущено: {skipped_total}"
            )
            if not result.groups:
                self._dup_empty_title.setText("Сканирование остановлено")
                self._dup_empty_sub.setText(
                    f"Проверка прервана пользователем. Проверено файлов: {result.checked_files}, "
                    f"пропущено: {skipped_total}."
                )
        else:
            skip_info = f"Пропущено системных: {result.skipped_system}"
            if result.skipped_files > 0:
                skip_info = f"{skip_info} • Ошибок доступа: {result.skipped_files}"
            self.dup_summary_label.setText(
                f"Найдено групп дубликатов: {len(result.groups)} "
                f"(можно освободить {format_volume_mb_gb(free_bytes)}) • {skip_info}"
            )
            if not result.groups:
                self._dup_empty_title.setText("Дубликаты не найдены")
                self._dup_empty_sub.setText(
                    f"В выбранных папках нет побайтово совпадающих файлов. "
                    f"Проверено: {pluralize_files(result.checked_files)} • {skip_info}."
                )

    def _on_duplicate_scan_failed(self, message: str) -> None:
        self._dup_scan_thread = None
        self._set_dup_scanning_state(False)
        self.dup_summary_label.setText(f"Ошибка сканирования: {message[:80]}")
        if not self._duplicate_groups:
            self._dup_empty_title.setText("Ошибка при сканировании")
            self._dup_empty_sub.setText(message)
            self.dup_left_stack.setCurrentIndex(1)

    def _populate_duplicates_tree(self) -> None:
        self.dup_tree.blockSignals(True)
        self.dup_tree.clear()
        total_copies = 0
        wasted_bytes = 0

        for group_idx, group in enumerate(self._duplicate_groups, start=1):
            group_item = QTreeWidgetItem(self.dup_tree)
            group_title = (
                f"Группа #{group_idx} • {pluralize_files(len(group.files))} • "
                f"{format_size(group.size)} • {group.sha256[:10]}"
            )
            group_item.setText(0, group_title)
            group_item.setText(1, "SHA-256")
            group_item.setText(2, format_size(group.size * (len(group.files) - 1)))
            group_item.setForeground(0, QColor("#CCCCCC"))
            group_item.setForeground(1, QColor("#8E8E8E"))
            group_item.setForeground(2, QColor("#F5B951"))
            group_font = QFont("Segoe UI", 9)
            group_font.setWeight(QFont.Weight.DemiBold)
            group_item.setFont(0, group_font)
            group_item.setExpanded(True)

            for file_idx, dup_file in enumerate(group.files):
                is_copy = file_idx > 0
                if is_copy:
                    total_copies += 1
                    wasted_bytes += dup_file.size

                child = QTreeWidgetItem(group_item)
                child.setText(0, dup_file.path.name)
                child.setIcon(0, self._get_file_icon(str(dup_file.path), dup_file.path.name))
                child.setToolTip(0, str(dup_file.path))
                child.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsUserCheckable
                )
                child.setCheckState(
                    0,
                    Qt.CheckState.Checked if is_copy else Qt.CheckState.Unchecked,
                )

                role_text = "Копия" if is_copy else "Оригинал"
                child.setText(1, role_text)
                child.setText(2, format_size(dup_file.size))
                if not is_copy:
                    child.setForeground(0, QColor("#E8F7FF"))
                    child.setForeground(1, QColor("#60CDFF"))
                    child.setBackground(0, QBrush(QColor(96, 205, 255, 18)))
                    child.setBackground(1, QBrush(QColor(96, 205, 255, 18)))
                    child.setBackground(2, QBrush(QColor(96, 205, 255, 18)))
                else:
                    child.setForeground(1, QColor("#FF8A80"))

                child.setData(
                    0,
                    Qt.ItemDataRole.UserRole,
                    {
                        "file": dup_file,
                        "sha256": group.sha256,
                        "is_copy": is_copy,
                    },
                )

        self.dup_tree.blockSignals(False)

        if self._duplicate_groups:
            self.dup_left_stack.setCurrentIndex(0)
            first_group = self.dup_tree.topLevelItem(0)
            if first_group and first_group.childCount() > 0:
                self.dup_tree.setCurrentItem(first_group.child(0))
        else:
            self._dup_empty_title.setText("Дубликаты не найдены")
            self._dup_empty_sub.setText(
                "В выбранных папках нет побайтово совпадающих файлов."
            )
            self.dup_left_stack.setCurrentIndex(1)
            self._clear_dup_inspector()

        self.dup_summary_label.setText(
            f"Групп: {len(self._duplicate_groups)} • Копий: {total_copies} ({format_size(wasted_bytes)})"
        )
        self._update_dup_selection_counter()

    def _clear_dup_inspector(self) -> None:
        self.dup_preview_label.setPixmap(QPixmap())
        self.dup_preview_label.setText("Выберите файл в дереве")
        self.dup_insp_filename.setText("Файл не выбран")
        self.dup_insp_path.setText("")
        self.dup_meta_role.setText("—")
        self.dup_meta_size.setText("—")
        self.dup_meta_res.setText("—")
        self.dup_meta_mtime.setText("—")
        self.dup_meta_hash.setText("—")
        self.dup_meta_hash.setToolTip("")

    def _on_dup_tree_current_changed(self, current: QTreeWidgetItem | None, _prev: QTreeWidgetItem | None) -> None:
        if current is None:
            self._clear_dup_inspector()
            return
        payload = current.data(0, Qt.ItemDataRole.UserRole)
        if not payload and current.childCount() > 0:
            payload = current.child(0).data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(payload, dict):
            self._clear_dup_inspector()
            return

        dup_file: DuplicateFile = payload["file"]
        sha256: str = payload["sha256"]
        is_copy: bool = payload["is_copy"]
        path = dup_file.path

        self.dup_insp_filename.setText(path.name)
        self.dup_insp_path.setText(str(path))
        self.dup_insp_path.setToolTip(str(path))

        self.dup_meta_role.setText("Копия (к удалению)" if is_copy else "Оригинал (сохранить)")
        self.dup_meta_role.setStyleSheet(
            f"color: {'#FF8A80' if is_copy else '#60CDFF'}; font-size: 8.5pt; font-weight: 600;"
        )
        self.dup_meta_size.setText(format_size(dup_file.size))
        self.dup_meta_mtime.setText(datetime.fromtimestamp(dup_file.mtime).strftime("%Y-%m-%d %H:%M:%S"))
        self.dup_meta_hash.setText(f"{sha256[:16]}…{sha256[-8:]}")
        self.dup_meta_hash.setToolTip(sha256)

        resolution_text = "—"
        if path.exists() and path.suffix.lower() in IMAGE_PREVIEW_EXTS:
            reader = QImageReader(str(path))
            img_size = reader.size()
            if img_size.isValid():
                resolution_text = f"{img_size.width()} × {img_size.height()} px"
            pm = QPixmap(str(path))
            if not pm.isNull():
                scaled = pm.scaled(
                    260,
                    156,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self.dup_preview_label.setPixmap(scaled)
                self.dup_preview_label.setText("")
            else:
                self._set_preview_fallback_icon(path)
        else:
            self._set_preview_fallback_icon(path)

        self.dup_meta_res.setText(resolution_text)

    def _set_preview_fallback_icon(self, path: Path) -> None:
        icon = self._get_file_icon(str(path), path.name)
        self.dup_preview_label.setPixmap(icon.pixmap(QSize(56, 56)))
        self.dup_preview_label.setText("")

    def _on_dup_tree_item_changed(self, _item: QTreeWidgetItem, _col: int) -> None:
        self._update_dup_selection_counter()

    def _on_dup_tree_double_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(payload, dict):
            reveal_in_explorer(payload["file"].path)

    def _selected_duplicate_entries(self) -> list[DuplicateFile]:
        selected: list[DuplicateFile] = []
        for g_idx in range(self.dup_tree.topLevelItemCount()):
            group_item = self.dup_tree.topLevelItem(g_idx)
            if group_item is None:
                continue
            for c_idx in range(group_item.childCount()):
                child = group_item.child(c_idx)
                if child and child.checkState(0) == Qt.CheckState.Checked:
                    payload = child.data(0, Qt.ItemDataRole.UserRole)
                    if isinstance(payload, dict):
                        selected.append(payload["file"])
        return selected

    def _update_dup_selection_counter(self) -> None:
        selected = self._selected_duplicate_entries()
        total_bytes = sum(f.size for f in selected)
        count = len(selected)
        self.dup_selected_info.setText(
            f"Выбрано: {pluralize_files(count)} ({format_size(total_bytes)})"
        )
        has_sel = count > 0
        self.btn_dup_trash.setEnabled(has_sel)
        self.btn_dup_folder.setEnabled(has_sel)

    def _delete_selected_duplicates(self, *, to_recycle: bool) -> None:
        paths = [f.path for f in self._selected_duplicate_entries()]
        if not paths:
            self.dup_summary_label.setText("Отметьте копии для удаления")
            return

        if to_recycle:
            results = send_to_recycle_bin(paths)
            ok_count = sum(1 for _, ok, _ in results if ok)
            self.dup_summary_label.setText(f"В корзину отправлено: {ok_count}/{len(paths)}")
        else:
            base_dir = Path(self.config.get("downloads_dir", Path.cwd())) / "_Дубликаты"
            results = move_to_duplicates_folder(paths, base_dir)
            ok_count = sum(1 for _, dest, _ in results if dest is not None)
            self.dup_summary_label.setText(f"Перемещено в _Дубликаты: {ok_count}/{len(paths)}")

        self.start_duplicate_scan()

    def _on_journal_double_clicked(self, row: int, _col: int) -> None:
        item = self.journal_table.item(row, 0)
        if item is None:
            return
        entry = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(entry, dict):
            return
        target_str = str(entry.get("source_path") if entry.get("undone") else entry.get("dest_path") or "")
        if not target_str:
            return
        target = Path(target_str)
        if target.exists():
            reveal_in_explorer(target)
        elif not reveal_in_explorer(target):
            self.status_label.setText(f"Файл не найден на диске: {target.name}")

    def _show_journal_context_menu(self, pos: QPoint) -> None:
        item = self.journal_table.itemAt(pos)
        if item is None:
            return
        row = item.row()
        self.journal_table.selectRow(row)
        name_item = self.journal_table.item(row, 0)
        if name_item is None:
            return
        entry = name_item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(entry, dict):
            return

        is_undone = bool(entry.get("undone"))
        target_str = str(entry.get("source_path") if is_undone else entry.get("dest_path") or "")
        target = Path(target_str) if target_str else Path()
        exists = bool(target_str) and target.exists()
        file_name = str(entry.get("file_name") or target.name)
        ext = Path(file_name).suffix.lower()
        entry_id = str(entry.get("id", ""))

        menu = QMenu(self)
        act_open = QAction(get_icon("open_file"), "Открыть файл", menu)
        act_open.setEnabled(exists)
        act_open.triggered.connect(lambda: open_path_in_os(target))

        act_reveal = QAction(get_icon("explorer"), "Показать в Проводнике", menu)
        act_reveal.setEnabled(exists or (bool(target_str) and target.parent.exists()))
        act_reveal.triggered.connect(lambda: reveal_in_explorer(target))

        act_undo = QAction(get_icon("undo"), "Откатить перемещение этого файла", menu)
        act_undo.setEnabled(not is_undone and bool(entry_id) and bool(entry.get("dest_path")))
        act_undo.triggered.connect(lambda: self._undo_specific_entry(entry_id))

        ext_label = ext if ext else ".ext"
        act_rule = QAction(get_icon("add"), f"Создать правило для расширения {ext_label}", menu)
        act_rule.setEnabled(bool(ext))
        act_rule.triggered.connect(lambda: self.open_add_rule_dialog(default_ext=ext))

        menu.addAction(act_open)
        menu.addAction(act_reveal)
        menu.addSeparator()
        menu.addAction(act_undo)
        menu.addAction(act_rule)
        menu.exec(self.journal_table.viewport().mapToGlobal(pos))

    def _on_file_organized(self, _result: OrganizeResult) -> None:
        self.refresh_all_views()

    def _on_batch_finished(self, _results: list[OrganizeResult]) -> None:
        self.btn_sort_now.setEnabled(True)
        self.refresh_all_views()

    def _on_worker_error(self, message: str) -> None:
        self.btn_sort_now.setEnabled(True)
        self.btn_dup_scan.setEnabled(True)
        self.status_label.setText(
            f"Элементов обработано: {self.history.processed_count()} | Ошибка: {message[:80]}"
        )

    def refresh_all_views(self) -> None:
        self.refresh_journal_table()
        self.refresh_downloads_view()
        self.refresh_screenshots_view()
        self.refresh_rules_table()
        self._update_status_bar()

    def _known_game_names(self) -> set[str]:
        games = set(self.config.get("screenshot_prefixes", {}).values())
        games.update(self.config.get("process_game_names", {}).values())
        games.add("Игры")
        return {g.strip().lower() for g in games if g}

    def refresh_journal_table(self) -> None:
        query = self.search_input.text() if hasattr(self, "search_input") else ""
        entries = self.history.get_entries(search=query)

        if not entries:
            self.journal_table.setRowCount(0)
            if query.strip():
                self._journal_empty_icon.setPixmap(render_svg_pixmap("search", "#666666", size=40))
                self._journal_empty_title.setText("Ничего не найдено")
                self._journal_empty_sub.setText(
                    f"По запросу «{query.strip()}» совпадений нет. Очистите строку поиска, чтобы увидеть весь журнал."
                )
            else:
                self._journal_empty_icon.setPixmap(render_svg_pixmap("empty_box", "#666666", size=40))
                self._journal_empty_title.setText("Журнал операций пуст")
                self._journal_empty_sub.setText(
                    "Новые файлы из отслеживаемых папок появятся здесь сразу после автоматической или ручной сортировки."
                )
            self.journal_stack.setCurrentIndex(1)
            return

        self.journal_stack.setCurrentIndex(0)
        self.journal_table.setRowCount(len(entries))
        game_names = self._known_game_names()
        screenshots_root = str(self.config.get("screenshots_dir", "")).lower()

        for row, entry in enumerate(entries):
            name = str(entry.get("file_name", ""))
            ts = str(entry.get("timestamp", ""))
            raw_cat = str(entry.get("category", ""))
            is_undone = bool(entry.get("undone"))
            is_dup = ("Дубликат" in raw_cat) or (entry.get("action") == "duplicate_move")
            cat_display = f"{raw_cat} [Отменено]" if is_undone else raw_cat

            dest = str(entry.get("dest_path", ""))
            source = str(entry.get("source_path", ""))
            compact_dest = format_compact_dest(dest)
            size_text = format_size(int(entry.get("size", 0)))

            active_path = source if is_undone and Path(source).exists() else dest
            file_icon = self._get_file_icon(active_path, name)

            name_item = QTableWidgetItem(file_icon, name)
            name_item.setData(Qt.ItemDataRole.UserRole, entry)
            name_item.setToolTip(dest or source)

            ts_item = QTableWidgetItem(ts)

            cat_base = raw_cat.split(" [", 1)[0].strip().lower()
            is_game = cat_base in game_names or (
                bool(screenshots_root) and source.lower().startswith(screenshots_root)
            )
            cat_item = QTableWidgetItem(cat_display)
            cat_item.setData(CategoryBadgeDelegate.ROLE_IS_GAME, is_game)
            cat_item.setData(CategoryBadgeDelegate.ROLE_IS_UNDONE, is_undone)
            cat_item.setData(CategoryBadgeDelegate.ROLE_IS_DUPLICATE, is_dup)
            cat_item.setToolTip(cat_display)

            dest_item = QTableWidgetItem(compact_dest)
            dest_item.setToolTip(dest)

            size_item = QTableWidgetItem(size_text)
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            if is_undone:
                muted = QColor("#787878")
                for cell in (name_item, ts_item, dest_item, size_item):
                    cell.setForeground(muted)
            else:
                ts_item.setForeground(QColor("#A8A8A8"))
                dest_item.setForeground(QColor("#CCCCCC"))
                size_item.setForeground(QColor("#B8B8B8"))

            self.journal_table.setItem(row, 0, name_item)
            self.journal_table.setItem(row, 1, ts_item)
            self.journal_table.setItem(row, 2, cat_item)
            self.journal_table.setItem(row, 3, dest_item)
            self.journal_table.setItem(row, 4, size_item)

    def refresh_downloads_view(self) -> None:
        downloads_dir = Path(self.config.get("downloads_dir", ""))
        status_text = f"Папка: {downloads_dir}"
        try:
            if downloads_dir.exists() and downloads_dir.is_dir():
                unsorted_count = sum(
                    1
                    for p in downloads_dir.iterdir()
                    if p.is_file() and self.organizer.is_eligible_file(p)
                )
                status_text += f"  •  Неразобранных файлов: {unsorted_count}"
            else:
                status_text += "  •  Папка не найдена"
        except OSError:
            status_text += "  •  Нет доступа"
        self.downloads_status_label.setText(status_text)

        clear_layout(self.downloads_grid)

        categories: dict[str, dict[str, Any]] = self.config.get("categories", {})
        cards_spec: list[tuple[str, Path, str]] = []
        for category, spec in categories.items():
            exts = spec.get("extensions", [])
            kws = spec.get("keywords", [])
            subtitle = ", ".join(exts[:6]) + ("…" if len(exts) > 6 else "")
            if kws:
                subtitle = f"{subtitle} • kw: {', '.join(kws[:3])}".strip(" •")
            cards_spec.append((category, downloads_dir / category, subtitle))

        tg_dir = downloads_dir / "Telegram"
        if tg_dir.exists() or "Telegram" not in categories:
            cards_spec.insert(0, ("Telegram", tg_dir, "Префиксы: photo_20*, video_20*"))

        for rule in self.config.get("custom_rules", []):
            cat_name = str(rule.get("category") or rule.get("name") or "").strip()
            if cat_name and all(c[0] != cat_name for c in cards_spec):
                exts = rule.get("extensions", [])
                cards_spec.append((cat_name, downloads_dir / cat_name, ", ".join(exts[:6])))

        cols = 3
        for c in range(cols):
            self.downloads_grid.setColumnStretch(c, 1)
        for idx, (category, cat_dir, subtitle) in enumerate(cards_spec):
            file_count = 0
            total_size = 0
            try:
                if cat_dir.exists() and cat_dir.is_dir():
                    for f in cat_dir.iterdir():
                        if f.is_file():
                            file_count += 1
                            total_size += f.stat().st_size
            except OSError:
                pass

            _, fg_col, _ = get_category_pill_style(category)
            card = self._build_folder_card(
                title=category,
                target_dir=cat_dir,
                file_count=file_count,
                total_bytes=total_size,
                subtitle=subtitle,
                accent_color=fg_col.name(),
            )
            self.downloads_grid.addWidget(card, idx // cols, idx % cols)

        spacer_row = (len(cards_spec) + cols - 1) // cols
        self.downloads_grid.setRowStretch(spacer_row, 1)

    def refresh_screenshots_view(self) -> None:
        shots_dir = Path(self.config.get("screenshots_dir", ""))
        status_text = f"Папка: {shots_dir}"
        subdirs: list[Path] = []
        try:
            if shots_dir.exists() and shots_dir.is_dir():
                unsorted_count = 0
                for p in shots_dir.iterdir():
                    if p.is_file() and self.organizer.is_eligible_file(p):
                        unsorted_count += 1
                    elif p.is_dir():
                        subdirs.append(p)
                status_text += f"  •  Новых скриншотов: {unsorted_count}"
            else:
                status_text += "  •  Папка не найдена"
        except OSError:
            status_text += "  •  Нет доступа"
        self.screenshots_status_label.setText(status_text)

        clear_layout(self.screenshots_grid)

        prefixes: dict[str, str] = self.config.get("screenshot_prefixes", {})
        proc_map: dict[str, str] = self.config.get("process_game_names", {})

        games: dict[str, Path] = {d.name: d for d in sorted(subdirs, key=lambda x: x.name.lower())}
        for game in set(prefixes.values()) | set(proc_map.values()):
            games.setdefault(game, shots_dir / game)

        cols = 3
        for c in range(cols):
            self.screenshots_grid.setColumnStretch(c, 1)
        sorted_games = sorted(games.items(), key=lambda kv: kv[0].lower())
        for idx, (game, game_dir) in enumerate(sorted_games):
            count = 0
            size = 0
            try:
                if game_dir.exists() and game_dir.is_dir():
                    for f in game_dir.iterdir():
                        if f.is_file():
                            count += 1
                            size += f.stat().st_size
            except OSError:
                pass
            game_prefixes = [k for k, v in prefixes.items() if v == game]
            game_procs = [k for k, v in proc_map.items() if v == game]
            meta_parts: list[str] = []
            if game_prefixes:
                meta_parts.append(f"Префиксы: {', '.join(game_prefixes)}")
            if game_procs:
                meta_parts.append(f"Процессы: {', '.join(game_procs)}")
            subtitle = " • ".join(meta_parts) if meta_parts else "Папка игры"

            card = self._build_folder_card(
                title=game,
                target_dir=game_dir,
                file_count=count,
                total_bytes=size,
                subtitle=subtitle,
                accent_color="#FF8A80",
            )
            self.screenshots_grid.addWidget(card, idx // cols, idx % cols)

        spacer_row = (len(sorted_games) + cols - 1) // cols
        self.screenshots_grid.setRowStretch(spacer_row, 1)

    def refresh_rules_table(self) -> None:
        clear_layout(self.rules_list_layout)

        categories: dict[str, dict[str, Any]] = self.config.get("categories", {})
        custom_rules: list[dict[str, Any]] = self.config.get("custom_rules", [])
        prefixes: dict[str, str] = self.config.get("screenshot_prefixes", {})
        disabled_prefixes = {
            str(p).strip().lower() for p in self.config.get("disabled_screenshot_prefixes", [])
        }

        added = 0
        if self._rules_filter in ("all", "custom"):
            for idx, rule in enumerate(custom_rules):
                cat_name = str(rule.get("category") or rule.get("name") or "")
                tags = list(rule.get("extensions", [])) + [
                    f"kw: {k}" for k in rule.get("keywords", [])
                ]
                card = self._build_rule_card(
                    title=cat_name,
                    type_label="Пользовательское правило",
                    tags=tags,
                    enabled=bool(rule.get("enabled", True)),
                    is_game=False,
                    can_delete=True,
                    on_toggle=lambda state, i=idx: self._toggle_custom_rule(i, state),
                    on_edit=lambda _c=False, i=idx: self._edit_custom_rule(i),
                    on_delete=lambda _c=False, i=idx: self._delete_custom_rule(i),
                )
                self.rules_list_layout.addWidget(card)
                added += 1

        if self._rules_filter in ("all", "base"):
            for category, spec in categories.items():
                tags = list(spec.get("extensions", [])) + [
                    f"kw: {k}" for k in spec.get("keywords", [])
                ]
                card = self._build_rule_card(
                    title=category,
                    type_label="Базовая категория",
                    tags=tags,
                    enabled=bool(spec.get("enabled", True)),
                    is_game=False,
                    can_delete=False,
                    on_toggle=lambda state, c=category: self._toggle_base_category(c, state),
                    on_edit=lambda _c=False, c=category: self._edit_base_category(c),
                )
                self.rules_list_layout.addWidget(card)
                added += 1

        if self._rules_filter in ("all", "prefixes"):
            for prefix, game in prefixes.items():
                is_enabled = prefix.lower() not in disabled_prefixes
                card = self._build_rule_card(
                    title=game,
                    type_label="Префикс скриншота",
                    tags=[f"{prefix}* → {game}"],
                    enabled=is_enabled,
                    is_game=True,
                    can_delete=True,
                    on_toggle=lambda state, p=prefix: self._toggle_prefix_rule(p, state),
                    on_edit=lambda _c=False, p=prefix: self._edit_prefix_rule(p),
                    on_delete=lambda _c=False, p=prefix: self._delete_prefix_rule(p),
                )
                self.rules_list_layout.addWidget(card)
                added += 1

        if added == 0:
            empty_w, _, _, _ = self._build_empty_state(
                "rules",
                "Нет правил в этом фильтре",
                "Создайте пользовательское правило кнопкой «Новое правило» справа сверху.",
            )
            self.rules_list_layout.addWidget(empty_w)

        self.rules_list_layout.addStretch(1)

    def _update_status_bar(self) -> None:
        count = self.history.processed_count()
        mode = self.config.get("mode", "auto")
        if mode == "manual":
            state = "ручной режим"
        elif self.watcher.is_running:
            state = "активен"
        else:
            state = "пауза"

        self.status_label.setText(f"Элементов обработано: {count} | Мониторинг: {state}")
        self.btn_start.setEnabled(not self.watcher.is_running)
        self.btn_pause.setEnabled(self.watcher.is_running)

        # Обновление информационных статус-чипов в шапке разделов
        if self.watcher.is_running:
            self.autopilot_dot.setStyleSheet("background-color: #6CCB5F; border-radius: 4px;")
            self.chip_autopilot_title.setText("Автопилот активен")
        elif mode == "manual":
            self.autopilot_dot.setStyleSheet("background-color: #7A7A7A; border-radius: 4px;")
            self.chip_autopilot_title.setText("Ручной режим")
        else:
            self.autopilot_dot.setStyleSheet("background-color: #7A7A7A; border-radius: 4px;")
            self.chip_autopilot_title.setText("Автопилот на паузе")

        dl_dir = Path(self.config.get("downloads_dir", ""))
        sc_dir = Path(self.config.get("screenshots_dir", ""))
        active_names: list[str] = []
        tooltip_lines: list[str] = []
        for label, folder in (("Загрузки", dl_dir), ("Скриншоты", sc_dir)):
            if str(folder):
                exists = folder.exists() and folder.is_dir()
                active_names.append(folder.name or str(folder))
                tooltip_lines.append(f"{label}: {folder} ({'доступна' if exists else 'ожидает создания'})")
        self.chip_autopilot_folders.setText(" • ".join(active_names) if active_names else "Папки не заданы")
        self.chip_autopilot.setToolTip("\n".join(tooltip_lines))

        ses_count, ses_bytes = self.history.session_stats(self._session_start_index)
        self.chip_session_val.setText(pluralize_files(ses_count))
        self.chip_volume_val.setText(format_volume_mb_gb(ses_bytes))
        all_time_bytes = self.history.total_moved_bytes()
        self.chip_volume.setToolTip(
            f"За сессию: {format_size(ses_bytes)}\nЗа всё время: {format_size(all_time_bytes)}"
        )

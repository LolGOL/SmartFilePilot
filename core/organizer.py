from __future__ import annotations

import ctypes
import hashlib
import re
import shutil
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal

from core.config import normalize_ext
from core.history import HistoryManager

IGNORED_FILENAMES = {"desktop.ini", "thumbs.db", ".ds_store"}
IGNORED_SYSTEM_PROCESSES = {
    "explorer.exe",
    "shellexperiencehost.exe",
    "searchhost.exe",
    "startmenuexperiencehost.exe",
    "snippingtool.exe",
    "screenclippinghost.exe",
    "applicationframehost.exe",
    "lockapp.exe",
    "dwm.exe",
    "python.exe",
    "pythonw.exe",
    "cmd.exe",
    "powershell.exe",
    "pwsh.exe",
    "windowsterminal.exe",
    "code.exe",
}
INVALID_PATH_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass
class OrganizeResult:
    source_path: Path
    dest_path: Path | None
    category: str
    size: int
    status: str  # "moved" | "renamed" | "duplicate" | "skipped"
    sha256: str = ""
    is_duplicate: bool = False


def compute_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} Б"
    value = float(size_bytes)
    for unit in ("КБ", "МБ", "ГБ", "ТБ"):
        value /= 1024.0
        if value < 1024.0 or unit == "ТБ":
            return f"{value:.1f} {unit}"
    return f"{size_bytes} Б"


def sanitize_folder_name(name: str) -> str:
    cleaned = INVALID_PATH_CHARS_RE.sub("_", name).strip(" .")
    return cleaned or "Прочее"


def get_foreground_process_name() -> str | None:
    """Возвращает имя исполняемого файла активного окна Windows (например, RobloxPlayerBeta.exe)."""
    if sys.platform != "win32":
        return None
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return None
        process_query_limited_info = 0x1000
        handle = kernel32.OpenProcess(process_query_limited_info, False, pid.value)
        if not handle:
            return None
        try:
            buf_size = ctypes.c_ulong(1024)
            buf = ctypes.create_unicode_buffer(buf_size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(buf_size)):
                return Path(buf.value).name
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return None
    return None


class FileOrganizer:
    """Умная сортировка загрузок и скриншотов с обработкой коллизий и SHA-256."""

    def __init__(
        self,
        config: dict[str, Any],
        history: HistoryManager,
        process_resolver: Callable[[], str | None] | None = None,
    ) -> None:
        self.config = config
        self.history = history
        self._process_resolver = process_resolver or get_foreground_process_name

    def update_config(self, config: dict[str, Any]) -> None:
        self.config = config

    def _temp_extensions(self) -> set[str]:
        return {normalize_ext(e) for e in self.config.get("temp_extensions", []) if e}

    def is_eligible_file(self, file_path: Path) -> bool:
        if not file_path.exists() or not file_path.is_file():
            return False
        name_lower = file_path.name.lower()
        if name_lower in IGNORED_FILENAMES or name_lower.startswith("."):
            return False
        if file_path.suffix.lower() in self._temp_extensions():
            return False
        return True

    def classify_download(self, file_path: Path) -> str | None:
        ext = file_path.suffix.lower()
        name_lower = file_path.name.lower()

        for rule in self.config.get("custom_rules", []):
            if not rule.get("enabled", True):
                continue
            rule_exts = {normalize_ext(e) for e in rule.get("extensions", []) if e}
            rule_kws = [str(k).strip().lower() for k in rule.get("keywords", []) if str(k).strip()]
            category = str(rule.get("category") or rule.get("name") or "").strip()
            if not category:
                continue
            if (ext and ext in rule_exts) or any(kw in name_lower for kw in rule_kws):
                return category

        categories: dict[str, dict[str, Any]] = self.config.get("categories", {})

        if name_lower.startswith(("photo_20", "video_20")) and self.config.get("telegram_enabled", True):
            return "Telegram"

        gif_spec = categories.get("GIF и анимации", {})
        if ext in {".gif", ".webp"} and gif_spec.get("enabled", True):
            return "GIF и анимации"

        for category, spec in categories.items():
            if not spec.get("enabled", True):
                continue
            kws = [str(k).strip().lower() for k in spec.get("keywords", []) if str(k).strip()]
            if any(kw in name_lower for kw in kws):
                return category

        for category, spec in categories.items():
            if not spec.get("enabled", True):
                continue
            exts = {normalize_ext(e) for e in spec.get("extensions", []) if e}
            if ext and ext in exts:
                return category

        return None

    def detect_screenshot_game(self, file_path: Path) -> str:
        name_lower = file_path.name.lower()
        prefixes: dict[str, str] = self.config.get("screenshot_prefixes", {})
        disabled_prefixes = {
            str(p).strip().lower() for p in self.config.get("disabled_screenshot_prefixes", [])
        }
        for prefix, game_name in sorted(prefixes.items(), key=lambda kv: len(kv[0]), reverse=True):
            if prefix.lower() in disabled_prefixes:
                continue
            if name_lower.startswith(prefix.lower()):
                return sanitize_folder_name(game_name)

        proc_name = self._process_resolver()
        if proc_name:
            proc_lower = proc_name.lower()
            proc_map: dict[str, str] = self.config.get("process_game_names", {})
            for exe_key, game_name in proc_map.items():
                if exe_key.lower() == proc_lower:
                    return sanitize_folder_name(game_name)
            if proc_lower not in IGNORED_SYSTEM_PROCESSES:
                return sanitize_folder_name(Path(proc_name).stem)

        return "Прочее"

    def _find_unique_path(self, target_dir: Path, stem: str, suffix: str) -> Path:
        index = 1
        while True:
            candidate = target_dir / f"{stem}_{index}{suffix}"
            if not candidate.exists():
                return candidate
            index += 1

    def _resolve_destination(
        self,
        src: Path,
        target_dir: Path,
        duplicates_root: Path,
    ) -> tuple[Path, str, bool, str]:
        target_dir.mkdir(parents=True, exist_ok=True)
        candidate = target_dir / src.name
        if not candidate.exists():
            return candidate, "moved", False, ""

        src_hash = compute_sha256(src)
        existing_candidates = [candidate]
        existing_candidates.extend(
            p for p in target_dir.glob(f"{src.stem}_*{src.suffix}") if p.is_file()
        )
        for existing in existing_candidates:
            try:
                if existing.stat().st_size == src.stat().st_size and compute_sha256(existing) == src_hash:
                    duplicates_root.mkdir(parents=True, exist_ok=True)
                    dup_dest = duplicates_root / src.name
                    if dup_dest.exists():
                        dup_dest = self._find_unique_path(duplicates_root, src.stem, src.suffix)
                    return dup_dest, "duplicate", True, src_hash
            except OSError:
                continue

        renamed = self._find_unique_path(target_dir, src.stem, src.suffix)
        return renamed, "renamed", False, src_hash

    def organize_file(
        self,
        file_path: Path,
        kind: Literal["downloads", "screenshots"] | None = None,
        batch_id: str = "",
    ) -> OrganizeResult:
        if not self.is_eligible_file(file_path):
            return OrganizeResult(file_path, None, "", 0, "skipped")

        downloads_dir = Path(self.config.get("downloads_dir", ""))
        screenshots_dir = Path(self.config.get("screenshots_dir", ""))

        if kind is None:
            try:
                parent_resolved = file_path.parent.resolve()
                if screenshots_dir and parent_resolved == screenshots_dir.resolve():
                    kind = "screenshots"
                else:
                    kind = "downloads"
            except OSError:
                kind = "downloads"

        if kind == "screenshots":
            category = self.detect_screenshot_game(file_path)
            base_root = file_path.parent
            target_dir = base_root / category
        else:
            category_or_none = self.classify_download(file_path)
            if not category_or_none:
                return OrganizeResult(file_path, None, "", file_path.stat().st_size, "skipped")
            category = category_or_none
            base_root = file_path.parent
            target_dir = base_root / sanitize_folder_name(category)

        size = file_path.stat().st_size
        duplicates_root = base_root / "_Дубликаты"
        dest_path, status, is_duplicate, sha256 = self._resolve_destination(
            file_path, target_dir, duplicates_root
        )

        shutil.move(str(file_path), str(dest_path))

        status_label = {
            "moved": "Перемещён",
            "renamed": "Переименован",
            "duplicate": "Дубликат (SHA-256)",
        }[status]
        display_category = f"{category} [Дубликат]" if is_duplicate else category

        self.history.record(
            action="duplicate_move" if is_duplicate else "move",
            source_path=file_path,
            dest_path=dest_path,
            category=display_category,
            size=size,
            sha256=sha256,
            status=status_label,
            batch_id=batch_id,
        )

        return OrganizeResult(
            source_path=file_path,
            dest_path=dest_path,
            category=display_category,
            size=size,
            status=status,
            sha256=sha256,
            is_duplicate=is_duplicate,
        )

    def organize_folder(
        self,
        folder: Path,
        kind: Literal["downloads", "screenshots"],
        batch_id: str | None = None,
    ) -> list[OrganizeResult]:
        results: list[OrganizeResult] = []
        if not folder.exists() or not folder.is_dir():
            return results
        try:
            entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            return results

        active_batch = uuid.uuid4().hex[:12] if batch_id is None else batch_id
        for entry in entries:
            if entry.is_file() and self.is_eligible_file(entry):
                try:
                    res = self.organize_file(entry, kind=kind, batch_id=active_batch)
                    if res.status != "skipped":
                        results.append(res)
                except OSError:
                    continue
        return results

    def organize_all(self) -> list[OrganizeResult]:
        results: list[OrganizeResult] = []
        batch_id = uuid.uuid4().hex[:12]
        downloads_dir = Path(self.config.get("downloads_dir", ""))
        screenshots_dir = Path(self.config.get("screenshots_dir", ""))
        results.extend(self.organize_folder(downloads_dir, "downloads", batch_id=batch_id))
        results.extend(self.organize_folder(screenshots_dir, "screenshots", batch_id=batch_id))
        return results

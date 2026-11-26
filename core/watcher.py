from __future__ import annotations

import ctypes
import os
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Literal

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from core.config import normalize_ext
from core.organizer import FileOrganizer, OrganizeResult

TEMP_EXTENSIONS = {".crdownload", ".part", ".tmp", ".opdownload"}
DEFAULT_WATCH_DIRS: dict[Literal["downloads", "screenshots"], Path] = {
    "downloads": Path.home() / "Downloads",
    "screenshots": Path.home() / "Pictures" / "Screenshots",
}


def is_temp_file(path: Path, temp_extensions: set[str] | None = None) -> bool:
    exts = temp_extensions or TEMP_EXTENSIONS
    return path.suffix.lower() in exts


def is_file_locked(path: Path) -> bool:
    """Проверяет, занят ли файл другим процессом (эксклюзивное открытие без sharing)."""
    if not path.exists() or not path.is_file():
        return True

    if sys.platform == "win32":
        kernel32 = ctypes.windll.kernel32
        generic_read = 0x80000000
        generic_write = 0x40000000
        open_existing = 3
        file_attr_normal = 0x80
        invalid_handle = ctypes.c_void_p(-1).value
        sharing_or_lock_errors = {32, 33}

        handle = kernel32.CreateFileW(
            str(path),
            generic_read | generic_write,
            0,
            None,
            open_existing,
            file_attr_normal,
            None,
        )
        if handle == invalid_handle:
            err = kernel32.GetLastError()
            if err in sharing_or_lock_errors:
                return True
            if err == 5:  # ERROR_ACCESS_DENIED (например, read-only): пробуем exclusive read
                ro_handle = kernel32.CreateFileW(
                    str(path),
                    generic_read,
                    0,
                    None,
                    open_existing,
                    file_attr_normal,
                    None,
                )
                if ro_handle == invalid_handle:
                    return True
                kernel32.CloseHandle(ro_handle)
                return False
            return True
        kernel32.CloseHandle(handle)
        return False

    try:
        with path.open("rb"):
            return False
    except OSError:
        return True


def wait_for_file_ready(
    path: Path,
    stabilization_ms: int = 500,
    timeout_s: float = 20.0,
    temp_extensions: set[str] | None = None,
    stop_event: threading.Event | None = None,
) -> bool:
    """Ждёт завершения записи: отсутствие временного расширения, блокировок и стабильность размера за 500 мс."""
    if is_temp_file(path, temp_extensions):
        return False

    deadline = time.monotonic() + timeout_s
    delay_s = max(0.05, stabilization_ms / 1000.0)

    while time.monotonic() < deadline:
        if stop_event and stop_event.is_set():
            return False
        if not path.exists() or not path.is_file() or is_temp_file(path, temp_extensions):
            return False
        if is_file_locked(path):
            time.sleep(0.25)
            continue
        try:
            size_before = path.stat().st_size
        except OSError:
            time.sleep(0.25)
            continue

        time.sleep(delay_s)

        if stop_event and stop_event.is_set():
            return False
        if not path.exists() or not path.is_file() or is_file_locked(path):
            time.sleep(0.2)
            continue
        try:
            size_after = path.stat().st_size
        except OSError:
            continue

        if size_after == size_before:
            return True

    return False


class _FolderEventHandler(FileSystemEventHandler):
    def __init__(
        self,
        watch_dir: Path,
        kind: Literal["downloads", "screenshots"],
        enqueue_cb: Callable[[Path, Literal["downloads", "screenshots"]], None],
    ) -> None:
        super().__init__()
        self.watch_dir = watch_dir.resolve()
        self.kind = kind
        self.enqueue_cb = enqueue_cb

    def _handle_path(self, raw_path: str | bytes) -> None:
        path_str = os.fsdecode(raw_path)
        path = Path(path_str)
        try:
            if path.parent.resolve() != self.watch_dir:
                return
        except OSError:
            return
        self.enqueue_cb(path, self.kind)

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._handle_path(event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory and getattr(event, "dest_path", None):
            self._handle_path(event.dest_path)


class FolderWatcher:
    """Фоновый наблюдатель папок на базе watchdog без блокировки GUI."""

    def __init__(
        self,
        organizer: FileOrganizer,
        on_organized: Callable[[OrganizeResult], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self.organizer = organizer
        self.on_organized = on_organized
        self.on_error = on_error
        self._observer: Observer | None = None
        self._queue: queue.Queue[tuple[Path, Literal["downloads", "screenshots"]]] = queue.Queue()
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._running = False
        self._paused = False
        self._ignored_until: dict[Path, float] = {}
        self._lock = threading.Lock()
        self._pending_dirs: list[tuple[Path, Literal["downloads", "screenshots"]]] = []
        self._observer_started = False
        self._last_pending_check = 0.0

    @property
    def is_running(self) -> bool:
        return self._running and not self._paused

    def ignore_temporarily(self, path: Path, seconds: float = 4.0) -> None:
        with self._lock:
            try:
                resolved = path.resolve()
            except OSError:
                resolved = path
            self._ignored_until[resolved] = time.monotonic() + seconds

    def _is_ignored(self, path: Path) -> bool:
        now = time.monotonic()
        with self._lock:
            expired = [p for p, exp in self._ignored_until.items() if exp <= now]
            for p in expired:
                del self._ignored_until[p]
            try:
                resolved = path.resolve()
            except OSError:
                resolved = path
            return resolved in self._ignored_until

    def _enqueue(self, path: Path, kind: Literal["downloads", "screenshots"]) -> None:
        if self._paused or not self._running:
            return
        if self._is_ignored(path):
            return
        self._queue.put((path, kind))

    def _schedule_folder(self, folder: Path, kind: Literal["downloads", "screenshots"]) -> bool:
        if self._observer is None:
            return False
        with os.scandir(folder):
            pass
        handler = _FolderEventHandler(folder, kind, self._enqueue)
        self._observer.schedule(handler, str(folder), recursive=False)
        return True

    def _check_pending_dirs(self) -> None:
        if not self._pending_dirs or self._observer is None:
            return
        now = time.monotonic()
        if now - self._last_pending_check < 2.0:
            return
        self._last_pending_check = now

        remaining: list[tuple[Path, Literal["downloads", "screenshots"]]] = []
        newly_scheduled = False
        for folder, kind in self._pending_dirs:
            try:
                if folder.exists() and folder.is_dir():
                    if self._schedule_folder(folder, kind):
                        newly_scheduled = True
                else:
                    remaining.append((folder, kind))
            except OSError as exc:
                remaining.append((folder, kind))
                if self.on_error:
                    self.on_error(f"Нет доступа к {folder}: {exc}")

        self._pending_dirs = remaining
        if newly_scheduled and not self._observer_started:
            try:
                self._observer.start()
                self._observer_started = True
            except OSError as exc:
                if self.on_error:
                    self.on_error(f"Ошибка наблюдателя: {exc}")

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            self._check_pending_dirs()
            try:
                path, kind = self._queue.get(timeout=0.3)
            except queue.Empty:
                continue

            if self._paused or self._is_ignored(path):
                continue

            temp_exts = {
                normalize_ext(e) for e in self.organizer.config.get("temp_extensions", []) if e
            } or TEMP_EXTENSIONS

            try:
                if not wait_for_file_ready(
                    path,
                    stabilization_ms=500,
                    timeout_s=20.0,
                    temp_extensions=temp_exts,
                    stop_event=self._stop_event,
                ):
                    continue
                if self._paused or self._is_ignored(path):
                    continue
                result = self.organizer.organize_file(path, kind=kind)
                if result.status != "skipped" and self.on_organized:
                    self.on_organized(result)
            except Exception as exc:
                if self.on_error:
                    self.on_error(str(exc))

    def start(self) -> None:
        if self._running:
            self._paused = False
            return

        self._stop_event.clear()
        self._paused = False
        self._observer = Observer()
        self._observer_started = False
        self._pending_dirs = []
        self._last_pending_check = time.monotonic()
        scheduled_any = False

        for cfg_key, kind in (("downloads_dir", "downloads"), ("screenshots_dir", "screenshots")):
            if cfg_key in self.organizer.config:
                raw_dir = self.organizer.config.get(cfg_key, "")
                if not raw_dir:
                    continue
                folder = Path(raw_dir)
            else:
                folder = DEFAULT_WATCH_DIRS[kind]

            try:
                if folder.exists() and folder.is_dir():
                    if self._schedule_folder(folder, kind):
                        scheduled_any = True
                else:
                    self._pending_dirs.append((folder, kind))
            except OSError as exc:
                if self.on_error:
                    self.on_error(f"Нет доступа к {folder}: {exc}")

        self._worker = threading.Thread(target=self._worker_loop, daemon=True, name="SmartFilePilotWorker")
        self._worker.start()

        if scheduled_any:
            try:
                self._observer.start()
                self._observer_started = True
            except OSError as exc:
                if self.on_error:
                    self.on_error(f"Ошибка наблюдателя: {exc}")

        self._running = True

    def pause(self) -> None:
        self._paused = True

    def stop(self) -> None:
        self._running = False
        self._paused = True
        self._stop_event.set()
        self._pending_dirs = []
        self._observer_started = False
        if self._observer is not None:
            try:
                if self._observer.is_alive():
                    self._observer.stop()
                    self._observer.join(timeout=2.0)
            except Exception:
                pass
            self._observer = None
        if self._worker is not None and self._worker.is_alive():
            self._worker.join(timeout=2.0)
            self._worker = None

    def restart(self) -> None:
        was_paused = self._paused
        self.stop()
        self.start()
        if was_paused:
            self._paused = True

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import hashlib
import os
import shutil
import stat as stat_mod
import sys
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

PREHASH_SAMPLE_BYTES = 16 * 1024
FULL_HASH_CHUNK_BYTES = 256 * 1024

DEFAULT_IGNORE_DIRS = {
    "_Дубликаты",
    "$Recycle.Bin",
    "System Volume Information",
    "Windows",
    "Program Files",
    "Program Files (x86)",
    "ProgramData",
    "AppData",
    ".venv",
    "venv",
    "node_modules",
    ".git",
    "__pycache__",
}


@dataclass
class DuplicateFile:
    path: Path
    size: int
    mtime: float


@dataclass
class DuplicateGroup:
    sha256: str
    size: int
    files: list[DuplicateFile]


@dataclass(frozen=True)
class ScanProgress:
    stage: int
    stage_label: str
    checked_files: int
    total_files: int
    current_dir: str
    skipped_files: int
    skipped_system: int
    percent: int


@dataclass
class DuplicateScanResult:
    groups: list[DuplicateGroup]
    checked_files: int
    skipped_files: int
    skipped_system: int
    cancelled: bool = False


def _normalize_dir_key(name: str) -> str:
    return name.casefold() if sys.platform == "win32" else name


def _is_symlink_or_junction(entry: os.DirEntry[str]) -> bool:
    try:
        if entry.is_symlink():
            return True
    except OSError:
        return True

    is_junction = getattr(entry, "is_junction", None)
    if callable(is_junction):
        try:
            if is_junction():
                return True
        except OSError:
            return True

    if sys.platform == "win32":
        reparse_flag = getattr(stat_mod, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        if reparse_flag:
            try:
                st = entry.stat(follow_symlinks=False)
                if getattr(st, "st_file_attributes", 0) & reparse_flag:
                    return True
            except OSError:
                return True
    return False


def _compute_prehash(
    path: Path,
    size: int,
    sample_bytes: int = PREHASH_SAMPLE_BYTES,
) -> str:
    """Считает быстрый пре-хеш по размеру, первым 16 КБ и последним 16 КБ файла."""
    digest = hashlib.sha256()
    digest.update(size.to_bytes(8, "little", signed=False))
    with path.open("rb") as fh:
        head = fh.read(sample_bytes)
        digest.update(head)
        if size > sample_bytes:
            tail_offset = max(sample_bytes, size - sample_bytes)
            fh.seek(tail_offset)
            tail = fh.read(sample_bytes)
            digest.update(tail)
    return digest.hexdigest()


def _compute_full_sha256(
    path: Path,
    chunk_bytes: int = FULL_HASH_CHUNK_BYTES,
    is_cancelled: Callable[[], bool] | None = None,
    on_chunk: Callable[[int], None] | None = None,
) -> str | None:
    """Считает полный SHA-256 чанками по 256 КБ с поддержкой отмены."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            if is_cancelled is not None and is_cancelled():
                return None
            chunk = fh.read(chunk_bytes)
            if not chunk:
                break
            digest.update(chunk)
            if on_chunk is not None:
                on_chunk(len(chunk))
    return digest.hexdigest()


def scan_duplicates_with_stats(
    folders: list[Path],
    ignore_dirs: set[str] | None = None,
    *,
    progress_callback: Callable[[ScanProgress], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    progress_interval_s: float = 0.1,
) -> DuplicateScanResult:
    """Отказоустойчивый 3-этапный поиск дубликатов (размер → пре-хеш 16+16 КБ → полный SHA-256)."""
    raw_excluded = ignore_dirs if ignore_dirs is not None else DEFAULT_IGNORE_DIRS
    excluded = {_normalize_dir_key(name) for name in raw_excluded}

    by_size: dict[int, list[DuplicateFile]] = defaultdict(list)
    seen_files: set[str] = set()
    seen_dirs: set[str] = set()
    checked_files = 0
    skipped_files = 0
    skipped_system = 0
    last_emit = 0.0

    def cancelled() -> bool:
        return is_cancelled is not None and is_cancelled()

    def emit_progress(
        stage: int,
        stage_label: str,
        stage_checked: int,
        stage_total: int,
        current_dir: str,
        percent: int,
        *,
        force: bool = False,
    ) -> None:
        nonlocal last_emit
        if progress_callback is None:
            return
        now = time.monotonic()
        if not force and (now - last_emit) < progress_interval_s:
            return
        last_emit = now
        progress_callback(
            ScanProgress(
                stage=stage,
                stage_label=stage_label,
                checked_files=stage_checked,
                total_files=stage_total,
                current_dir=current_dir,
                skipped_files=skipped_files,
                skipped_system=skipped_system,
                percent=percent,
            )
        )

    # Этап 1: обход папок через os.scandir(follow_symlinks=False) и группировка по размеру
    stage1_label = "Этап 1/3: Сканирование файлов"
    dir_stack: list[Path] = []
    for root_folder in reversed(folders):
        if not str(root_folder).strip():
            continue
        try:
            if root_folder.exists() and root_folder.is_dir() and not root_folder.is_symlink():
                dir_stack.append(root_folder)
        except OSError:
            skipped_files += 1

    while dir_stack:
        if cancelled():
            return DuplicateScanResult([], checked_files, skipped_files, skipped_system, cancelled=True)

        current_dir = dir_stack.pop()
        norm_dir = os.path.normcase(os.path.abspath(str(current_dir)))
        if norm_dir in seen_dirs:
            continue
        seen_dirs.add(norm_dir)

        emit_progress(1, stage1_label, checked_files, 0, str(current_dir), -1)

        try:
            with os.scandir(current_dir) as entries:
                subdirs: list[Path] = []
                for entry in entries:
                    if cancelled():
                        return DuplicateScanResult(
                            [], checked_files, skipped_files, skipped_system, cancelled=True
                        )

                    if _is_symlink_or_junction(entry):
                        skipped_system += 1
                        continue

                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                    except (PermissionError, OSError):
                        skipped_files += 1
                        continue

                    if is_dir:
                        if _normalize_dir_key(entry.name) in excluded:
                            skipped_system += 1
                            continue
                        subdirs.append(Path(entry.path))
                        continue

                    try:
                        if not entry.is_file(follow_symlinks=False):
                            continue
                        st = entry.stat(follow_symlinks=False)
                    except (PermissionError, OSError):
                        skipped_files += 1
                        continue

                    if st.st_size <= 0:
                        continue

                    norm_file = os.path.normcase(os.path.abspath(entry.path))
                    if norm_file in seen_files:
                        continue
                    seen_files.add(norm_file)

                    checked_files += 1
                    by_size[st.st_size].append(
                        DuplicateFile(path=Path(entry.path), size=st.st_size, mtime=st.st_mtime)
                    )
                    emit_progress(1, stage1_label, checked_files, 0, str(current_dir), -1)

                for sub in reversed(subdirs):
                    dir_stack.append(sub)
        except (PermissionError, OSError):
            skipped_files += 1
            continue

    size_candidates = [items for items in by_size.values() if len(items) >= 2]
    if not size_candidates:
        emit_progress(1, stage1_label, checked_files, checked_files, "", 100, force=True)
        return DuplicateScanResult([], checked_files, skipped_files, skipped_system, cancelled=False)

    # Этап 2: быстрый пре-хеш (первые 16 КБ + последние 16 КБ)
    stage2_label = "Этап 2/3: Быстрый пре-хеш (16 КБ)"
    stage2_total = sum(len(items) for items in size_candidates)
    stage2_done = 0
    by_prehash: dict[tuple[int, str], list[DuplicateFile]] = defaultdict(list)

    emit_progress(2, stage2_label, 0, stage2_total, "", 0, force=True)

    for candidates in size_candidates:
        for item in candidates:
            if cancelled():
                return DuplicateScanResult([], checked_files, skipped_files, skipped_system, cancelled=True)
            try:
                prehash = _compute_prehash(item.path, item.size)
                by_prehash[(item.size, prehash)].append(item)
            except (PermissionError, OSError):
                skipped_files += 1
            stage2_done += 1
            pct = int((stage2_done / stage2_total) * 100) if stage2_total else 100
            emit_progress(2, stage2_label, stage2_done, stage2_total, str(item.path.parent), pct)

    prehash_candidates = [items for items in by_prehash.values() if len(items) >= 2]
    if not prehash_candidates:
        emit_progress(2, stage2_label, stage2_done, stage2_total, "", 100, force=True)
        return DuplicateScanResult([], checked_files, skipped_files, skipped_system, cancelled=False)

    # Этап 3: полный SHA-256 (чанками по 256 КБ)
    stage3_label = "Этап 3/3: Полный SHA-256"
    stage3_total_files = sum(len(items) for items in prehash_candidates)
    stage3_total_bytes = sum(item.size for items in prehash_candidates for item in items)
    stage3_done_files = 0
    stage3_done_bytes = 0
    by_hash: dict[tuple[int, str], list[DuplicateFile]] = defaultdict(list)

    emit_progress(3, stage3_label, 0, stage3_total_files, "", 0, force=True)

    for candidates in prehash_candidates:
        for item in candidates:
            if cancelled():
                return DuplicateScanResult([], checked_files, skipped_files, skipped_system, cancelled=True)

            item_dir = str(item.path.parent)
            bytes_read_for_item = 0

            def _on_chunk(n_bytes: int) -> None:
                nonlocal stage3_done_bytes, bytes_read_for_item
                bytes_read_for_item += n_bytes
                stage3_done_bytes += n_bytes
                pct = int((stage3_done_bytes / stage3_total_bytes) * 100) if stage3_total_bytes else 100
                emit_progress(3, stage3_label, stage3_done_files, stage3_total_files, item_dir, pct)

            try:
                digest = _compute_full_sha256(
                    item.path,
                    is_cancelled=cancelled,
                    on_chunk=_on_chunk,
                )
            except (PermissionError, OSError):
                skipped_files += 1
                # Компенсируем прогресс байтов для пропущенного файла
                remaining = max(0, item.size - bytes_read_for_item)
                stage3_done_bytes += remaining
                stage3_done_files += 1
                continue

            if digest is None:
                return DuplicateScanResult([], checked_files, skipped_files, skipped_system, cancelled=True)

            by_hash[(item.size, digest)].append(item)
            stage3_done_files += 1
            pct = int((stage3_done_bytes / stage3_total_bytes) * 100) if stage3_total_bytes else 100
            emit_progress(3, stage3_label, stage3_done_files, stage3_total_files, item_dir, pct)

    groups: list[DuplicateGroup] = []
    for (size, digest), files in by_hash.items():
        if len(files) >= 2:
            ordered = sorted(files, key=lambda f: (f.mtime, str(f.path).lower()))
            groups.append(DuplicateGroup(sha256=digest, size=size, files=ordered))

    groups.sort(key=lambda g: g.size * (len(g.files) - 1), reverse=True)
    emit_progress(3, stage3_label, stage3_total_files, stage3_total_files, "", 100, force=True)
    return DuplicateScanResult(
        groups=groups,
        checked_files=checked_files,
        skipped_files=skipped_files,
        skipped_system=skipped_system,
        cancelled=False,
    )


def scan_duplicates(
    folders: list[Path],
    ignore_dirs: set[str] | None = None,
    *,
    progress_callback: Callable[[ScanProgress], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    progress_interval_s: float = 0.1,
) -> list[DuplicateGroup]:
    """Ищет дубликаты по размеру и SHA-256 в указанных папках."""
    return scan_duplicates_with_stats(
        folders,
        ignore_dirs=ignore_dirs,
        progress_callback=progress_callback,
        is_cancelled=is_cancelled,
        progress_interval_s=progress_interval_s,
    ).groups


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", wintypes.LPVOID),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def send_to_recycle_bin(paths: list[Path]) -> list[tuple[Path, bool, str]]:
    """Безопасно перемещает файлы в корзину Windows через SHFileOperationW (FOF_ALLOWUNDO)."""
    results: list[tuple[Path, bool, str]] = []
    if sys.platform != "win32":
        for path in paths:
            results.append((path, False, "Поддерживается только на Windows"))
        return results

    fo_delete = 3
    fof_silent = 0x0004
    fof_noconfirmation = 0x0010
    fof_allowundo = 0x0040
    fof_noerrorui = 0x0400
    flags = fof_allowundo | fof_noconfirmation | fof_silent | fof_noerrorui

    sh_file_op = ctypes.windll.shell32.SHFileOperationW
    sh_file_op.argtypes = [ctypes.POINTER(_SHFILEOPSTRUCTW)]
    sh_file_op.restype = ctypes.c_int

    for path in paths:
        if not path.exists():
            results.append((path, False, "Файл не найден"))
            continue
        op = _SHFILEOPSTRUCTW(
            hwnd=None,
            wFunc=fo_delete,
            pFrom=f"{path}\0\0",
            pTo=None,
            fFlags=flags,
            fAnyOperationsAborted=False,
            hNameMappings=None,
            lpszProgressTitle=None,
        )
        code = sh_file_op(ctypes.byref(op))
        ok = code == 0 and not op.fAnyOperationsAborted and not path.exists()
        msg = "В корзине" if ok else f"Ошибка SHFileOperationW: {code}"
        results.append((path, ok, msg))
    return results


def move_to_duplicates_folder(
    paths: list[Path],
    target_dir: Path,
) -> list[tuple[Path, Path | None, str]]:
    """Перемещает выбранные дубликаты в папку _Дубликаты без перезаписи."""
    target_dir.mkdir(parents=True, exist_ok=True)
    results: list[tuple[Path, Path | None, str]] = []
    for src in paths:
        if not src.exists():
            results.append((src, None, "Файл не найден"))
            continue
        dest = target_dir / src.name
        if dest.exists():
            idx = 1
            while True:
                candidate = target_dir / f"{src.stem}_{idx}{src.suffix}"
                if not candidate.exists():
                    dest = candidate
                    break
                idx += 1
        try:
            shutil.move(str(src), str(dest))
            results.append((src, dest, "Перемещён в _Дубликаты"))
        except OSError as exc:
            results.append((src, None, str(exc)))
    return results

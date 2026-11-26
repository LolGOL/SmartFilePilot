from __future__ import annotations

import json
import shutil
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from core.config import get_base_dir


@dataclass
class HistoryEntry:
    id: str
    timestamp: str
    file_name: str
    action: str
    source_path: str
    dest_path: str
    category: str
    size: int
    sha256: str = ""
    status: str = "Перемещён"
    undone: bool = False
    batch_id: str = ""


class HistoryManager:
    """Потокобезопасный журнал операций с сохранением в history.json и откатом."""

    def __init__(self, history_path: Path | None = None) -> None:
        base_dir = get_base_dir()
        self.history_path = history_path or (base_dir / "history.json")
        self._lock = threading.Lock()
        self._entries: list[dict] = self._load()

    def _load(self) -> list[dict]:
        if not self.history_path.exists():
            return []
        try:
            raw = json.loads(self.history_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                return [item for item in raw if isinstance(item, dict)]
        except (OSError, json.JSONDecodeError):
            pass
        return []

    def _save(self) -> None:
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        self.history_path.write_text(
            json.dumps(self._entries, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def record(
        self,
        *,
        action: str,
        source_path: str | Path,
        dest_path: str | Path,
        category: str,
        size: int,
        sha256: str = "",
        status: str = "Перемещён",
        batch_id: str = "",
    ) -> HistoryEntry:
        src = Path(source_path)
        dst = Path(dest_path)
        entry = HistoryEntry(
            id=uuid.uuid4().hex[:12],
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            file_name=src.name,
            action=action,
            source_path=str(src),
            dest_path=str(dst),
            category=category,
            size=size,
            sha256=sha256,
            status=status,
            undone=False,
            batch_id=batch_id,
        )
        with self._lock:
            self._entries.append(asdict(entry))
            self._save()
        return entry

    def get_entries(self, search: str = "", limit: int | None = 500) -> list[dict]:
        query = search.strip().lower()
        with self._lock:
            items = list(reversed(self._entries))
        if query:
            items = [
                item
                for item in items
                if query in str(item.get("file_name", "")).lower()
                or query in str(item.get("category", "")).lower()
                or query in str(item.get("dest_path", "")).lower()
                or query in str(item.get("status", "")).lower()
                or query in str(item.get("timestamp", "")).lower()
            ]
        if limit is not None:
            return items[:limit]
        return items

    def processed_count(self) -> int:
        with self._lock:
            return sum(1 for item in self._entries if not item.get("undone"))

    def total_count(self) -> int:
        with self._lock:
            return len(self._entries)

    def session_stats(self, start_index: int) -> tuple[int, int]:
        """Возвращает (количество_активных, суммарный_размер_байт) для записей начиная с start_index."""
        with self._lock:
            slice_entries = self._entries[max(0, start_index) :]
            active = [item for item in slice_entries if not item.get("undone")]
            return len(active), sum(int(item.get("size", 0)) for item in active)

    def total_moved_bytes(self) -> int:
        with self._lock:
            return sum(int(item.get("size", 0)) for item in self._entries if not item.get("undone"))

    def _undo_item(self, item: dict) -> HistoryEntry:
        dest = Path(item["dest_path"])
        source = Path(item["source_path"])
        restored_to = source

        if dest.exists():
            source.parent.mkdir(parents=True, exist_ok=True)
            if restored_to.exists():
                counter = 1
                while True:
                    candidate = source.parent / f"{source.stem}_restored_{counter}{source.suffix}"
                    if not candidate.exists():
                        restored_to = candidate
                        break
                    counter += 1
            shutil.move(str(dest), str(restored_to))

        item["undone"] = True
        item["status"] = "Отменено"

        return HistoryEntry(
            id=str(item.get("id", "")),
            timestamp=str(item.get("timestamp", "")),
            file_name=str(item.get("file_name", "")),
            action=str(item.get("action", "")),
            source_path=str(restored_to),
            dest_path=str(dest),
            category=str(item.get("category", "")),
            size=int(item.get("size", 0)),
            sha256=str(item.get("sha256", "")),
            status="Отменено",
            undone=True,
            batch_id=str(item.get("batch_id", "")),
        )

    def undo_entry(self, entry_id: str) -> HistoryEntry | None:
        """Откатывает конкретную неотменённую операцию по её ID."""
        if not entry_id:
            return None
        with self._lock:
            for item in self._entries:
                if (
                    str(item.get("id", "")) == entry_id
                    and not item.get("undone")
                    and item.get("dest_path")
                    and item.get("source_path")
                ):
                    result = self._undo_item(item)
                    self._save()
                    return result
        return None

    def undo_last(self) -> HistoryEntry | None:
        """Откатывает последнюю неотменённую операцию перемещения."""
        with self._lock:
            target_idx = -1
            for idx in range(len(self._entries) - 1, -1, -1):
                item = self._entries[idx]
                if not item.get("undone") and item.get("dest_path") and item.get("source_path"):
                    target_idx = idx
                    break

            if target_idx < 0:
                return None

            result = self._undo_item(self._entries[target_idx])
            self._save()
            return result

    def undo_batch(self) -> list[HistoryEntry]:
        """Откатывает всю последнюю пачку операций (или последнюю одиночную операцию)."""
        with self._lock:
            last_idx = -1
            for idx in range(len(self._entries) - 1, -1, -1):
                item = self._entries[idx]
                if not item.get("undone") and item.get("dest_path") and item.get("source_path"):
                    last_idx = idx
                    break

            if last_idx < 0:
                return []

            target_batch = str(self._entries[last_idx].get("batch_id") or "")
            undone_entries: list[HistoryEntry] = []

            if target_batch:
                for idx in range(last_idx, -1, -1):
                    item = self._entries[idx]
                    if (
                        not item.get("undone")
                        and str(item.get("batch_id") or "") == target_batch
                        and item.get("dest_path")
                        and item.get("source_path")
                    ):
                        undone_entries.append(self._undo_item(item))
            else:
                undone_entries.append(self._undo_item(self._entries[last_idx]))

            self._save()
            return undone_entries

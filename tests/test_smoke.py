from __future__ import annotations

import copy
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.config import (
    DEFAULT_CONFIG,
    get_base_dir,
    get_default_config_path,
    get_resource_path,
    load_config,
    save_config,
)
from core.duplicates import move_to_duplicates_folder, scan_duplicates, scan_duplicates_with_stats
from core.history import HistoryManager
from core.organizer import FileOrganizer
from core.watcher import DEFAULT_WATCH_DIRS, FolderWatcher, is_file_locked, is_temp_file, wait_for_file_ready


class SmartFilePilotSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.downloads = self.root / "Downloads"
        self.screenshots = self.root / "Screenshots"
        self.downloads.mkdir(parents=True, exist_ok=True)
        self.screenshots.mkdir(parents=True, exist_ok=True)

        self.config = copy.deepcopy(DEFAULT_CONFIG)
        self.config["downloads_dir"] = str(self.downloads)
        self.config["screenshots_dir"] = str(self.screenshots)
        self.config["custom_rules"] = [
            {
                "name": "3D-модели",
                "category": "3D-модели",
                "extensions": [".blend"],
                "keywords": [],
            }
        ]
        self.history = HistoryManager(self.root / "history.json")

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_download_categorization_collisions_and_undo(self) -> None:
        organizer = FileOrganizer(self.config, self.history)

        archive = self.downloads / "pack.zip"
        archive.write_bytes(b"zip-content-1")
        custom_file = self.downloads / "scene.blend"
        custom_file.write_bytes(b"blend-data")
        temp_file = self.downloads / "incomplete.crdownload"
        temp_file.write_bytes(b"partial")

        res_zip = organizer.organize_file(archive, kind="downloads")
        res_blend = organizer.organize_file(custom_file, kind="downloads")
        res_tmp = organizer.organize_file(temp_file, kind="downloads")

        self.assertEqual(res_zip.category, "Архивы")
        self.assertTrue((self.downloads / "Архивы" / "pack.zip").exists())
        self.assertEqual(res_blend.category, "3D-модели")
        self.assertTrue((self.downloads / "3D-модели" / "scene.blend").exists())
        self.assertEqual(res_tmp.status, "skipped")
        self.assertTrue(temp_file.exists())

        # Коллизия имени с другим содержимым -> _1
        archive_diff = self.downloads / "pack.zip"
        archive_diff.write_bytes(b"zip-content-2")
        res_renamed = organizer.organize_file(archive_diff, kind="downloads")
        self.assertEqual(res_renamed.status, "renamed")
        self.assertEqual(res_renamed.dest_path, self.downloads / "Архивы" / "pack_1.zip")
        self.assertTrue((self.downloads / "Архивы" / "pack_1.zip").exists())

        # Коллизия имени с тем же SHA-256 -> пометка дубликата и _Дубликаты
        archive_dup = self.downloads / "pack.zip"
        archive_dup.write_bytes(b"zip-content-1")
        res_dup = organizer.organize_file(archive_dup, kind="downloads")
        self.assertEqual(res_dup.status, "duplicate")
        self.assertTrue(res_dup.is_duplicate)
        self.assertTrue((self.downloads / "_Дубликаты" / "pack.zip").exists())

        # Откат последней операции возвращает дубликат на исходное место
        undone = self.history.undo_last()
        self.assertIsNotNone(undone)
        self.assertTrue(archive_dup.exists())
        self.assertFalse((self.downloads / "_Дубликаты" / "pack.zip").exists())

    def test_screenshot_game_detection(self) -> None:
        # 1) По префиксу имени файла
        organizer_prefix = FileOrganizer(self.config, self.history, process_resolver=lambda: "explorer.exe")
        roblox_shot = self.screenshots / "RobloxScreenShot20260101_001.png"
        roblox_shot.write_bytes(b"png-roblox")

        res_roblox = organizer_prefix.organize_file(roblox_shot, kind="screenshots")
        self.assertEqual(res_roblox.category, "Roblox")
        self.assertTrue((self.screenshots / "Roblox" / roblox_shot.name).exists())

        # 2) По активному процессу окна
        organizer_proc = FileOrganizer(self.config, self.history, process_resolver=lambda: "cs2.exe")
        generic_shot = self.screenshots / "Screenshot 2026-11-26.png"
        generic_shot.write_bytes(b"png-cs2")

        res_cs2 = organizer_proc.organize_file(generic_shot, kind="screenshots")
        self.assertEqual(res_cs2.category, "Counter-Strike 2")
        self.assertTrue((self.screenshots / "Counter-Strike 2" / generic_shot.name).exists())

    def test_duplicates_sha256_and_watcher_readiness(self) -> None:
        f1 = self.downloads / "a.txt"
        f2 = self.downloads / "sub" / "b.txt"
        f3 = self.downloads / "unique.txt"
        f2.parent.mkdir(parents=True, exist_ok=True)

        payload = b"identical-payload-for-sha256"
        f1.write_bytes(payload)
        f2.write_bytes(payload)
        f3.write_bytes(b"different-payload")

        groups = scan_duplicates([self.downloads])
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0].files), 2)

        moved = move_to_duplicates_folder([groups[0].files[1].path], self.downloads / "_Дубликаты")
        self.assertEqual(len(moved), 1)
        self.assertIsNotNone(moved[0][1])
        self.assertEqual(len(scan_duplicates([self.downloads])), 0)

        self.assertTrue(is_temp_file(self.downloads / "file.part"))
        self.assertFalse(is_file_locked(f1))
        self.assertTrue(wait_for_file_ready(f1, stabilization_ms=500, timeout_s=3.0))

    def test_duplicates_three_stage_sha256_empty_and_ignore_dirs(self) -> None:
        head = b"A" * (16 * 1024)
        tail = b"Z" * (16 * 1024)
        mid1 = b"M" * (32 * 1024)
        mid2 = b"M" * (16 * 1024) + b"X" + b"M" * (16 * 1024 - 1)

        # Одинаковые размер и пре-хеш (первые 16 КБ + последние 16 КБ), но разная середина -> не дубликаты
        f_same_edges_1 = self.downloads / "edges_1.bin"
        f_same_edges_2 = self.downloads / "edges_2.bin"
        f_same_edges_1.write_bytes(head + mid1 + tail)
        f_same_edges_2.write_bytes(head + mid2 + tail)

        # Одинаковый размер, но разные первые 16 КБ -> отсев на этапе 2
        f_diff_head = self.downloads / "diff_head.bin"
        f_diff_head.write_bytes((b"B" * (16 * 1024)) + mid1 + tail)

        # Истинные дубликаты > 32 КБ
        dup_payload = head + (b"D" * (40 * 1024)) + tail
        f_dup_1 = self.downloads / "real_dup_1.bin"
        f_dup_2 = self.downloads / "nested" / "real_dup_2.bin"
        f_dup_2.parent.mkdir(parents=True, exist_ok=True)
        f_dup_1.write_bytes(dup_payload)
        f_dup_2.write_bytes(dup_payload)

        # Пустые файлы (size == 0) должны игнорироваться
        (self.downloads / "empty_1.txt").write_bytes(b"")
        (self.downloads / "empty_2.txt").write_bytes(b"")

        # Системные и служебные директории должны игнорироваться
        for ignored in ("$Recycle.Bin", "Windows", "AppData", ".venv", "node_modules", ".git", "__pycache__"):
            ignored_dir = self.downloads / ignored
            ignored_dir.mkdir(parents=True, exist_ok=True)
            (ignored_dir / "sys_copy_a.bin").write_bytes(b"system-dup-payload")
            (ignored_dir / "sys_copy_b.bin").write_bytes(b"system-dup-payload")

        progress_events = []
        result = scan_duplicates_with_stats(
            [self.downloads],
            progress_callback=progress_events.append,
            progress_interval_s=0.0,
        )

        self.assertFalse(result.cancelled)
        self.assertEqual(len(result.groups), 1)
        self.assertEqual(result.groups[0].sha256, hashlib.sha256(dup_payload).hexdigest())
        self.assertEqual({f.path for f in result.groups[0].files}, {f_dup_1, f_dup_2})
        self.assertGreaterEqual(result.skipped_system, 7)
        self.assertEqual(result.skipped_files, 0)
        self.assertEqual({p.stage for p in progress_events}, {1, 2, 3})

    def test_duplicates_permission_error_and_cancellation(self) -> None:
        payload = b"accessible-duplicate-data" * 50
        ok_1 = self.downloads / "ok_1.dat"
        ok_2 = self.downloads / "ok_2.dat"
        locked_1 = self.downloads / "locked_1.dat"
        locked_2 = self.downloads / "locked_2.dat"

        ok_1.write_bytes(payload)
        ok_2.write_bytes(payload)
        locked_1.write_bytes(b"secret-same-size-data" * 10)
        locked_2.write_bytes(b"secret-same-size-data" * 10)

        orig_open = Path.open

        def guarded_open(path_self: Path, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
            if path_self.name == "locked_1.dat":
                raise PermissionError("Access denied")
            return orig_open(path_self, *args, **kwargs)

        with mock.patch.object(Path, "open", autospec=True, side_effect=guarded_open):
            result = scan_duplicates_with_stats([self.downloads])

        self.assertEqual(result.skipped_files, 1)
        self.assertEqual(len(result.groups), 1)
        self.assertEqual({f.path for f in result.groups[0].files}, {ok_1, ok_2})

        cancelled_result = scan_duplicates_with_stats([self.downloads], is_cancelled=lambda: True)
        self.assertTrue(cancelled_result.cancelled)
        self.assertEqual(cancelled_result.groups, [])

    def test_telegram_and_gif_animation_rules(self) -> None:
        organizer = FileOrganizer(self.config, self.history)

        tg_photo = self.downloads / "photo_2026-11-26_10-00-00.jpg"
        tg_photo.write_bytes(b"tg-photo")
        tg_video = self.downloads / "video_2026-11-26_10-00-01.mp4"
        tg_video.write_bytes(b"tg-video")
        gif_file = self.downloads / "funny.gif"
        gif_file.write_bytes(b"gif-bytes")
        webp_file = self.downloads / "sticker.webp"
        webp_file.write_bytes(b"webp-bytes")
        png_file = self.downloads / "normal.png"
        png_file.write_bytes(b"png-bytes")

        res_tg_photo = organizer.organize_file(tg_photo, kind="downloads")
        res_tg_video = organizer.organize_file(tg_video, kind="downloads")
        res_gif = organizer.organize_file(gif_file, kind="downloads")
        res_webp = organizer.organize_file(webp_file, kind="downloads")
        res_png = organizer.organize_file(png_file, kind="downloads")

        self.assertEqual(res_tg_photo.category, "Telegram")
        self.assertTrue((self.downloads / "Telegram" / tg_photo.name).exists())
        self.assertEqual(res_tg_video.category, "Telegram")
        self.assertTrue((self.downloads / "Telegram" / tg_video.name).exists())
        self.assertEqual(res_gif.category, "GIF и анимации")
        self.assertTrue((self.downloads / "GIF и анимации" / gif_file.name).exists())
        self.assertEqual(res_webp.category, "GIF и анимации")
        self.assertTrue((self.downloads / "GIF и анимации" / webp_file.name).exists())
        self.assertEqual(res_png.category, "Изображения")
        self.assertTrue((self.downloads / "Изображения" / png_file.name).exists())

    def test_undo_batch_rolls_back_mass_sort(self) -> None:
        organizer = FileOrganizer(self.config, self.history, process_resolver=lambda: "cs2.exe")

        single_file = self.downloads / "single.zip"
        single_file.write_bytes(b"single")
        organizer.organize_file(single_file, kind="downloads")

        batch_files = [
            self.downloads / "photo_2026-11-26_12-00-00.jpg",
            self.downloads / "anim.gif",
            self.downloads / "doc.pdf",
            self.screenshots / "RobloxScreenShot_001.png",
        ]
        for idx, path in enumerate(batch_files):
            path.write_bytes(f"payload-{idx}".encode("utf-8"))

        results = organizer.organize_all()
        self.assertEqual(len(results), 4)
        for path in batch_files:
            self.assertFalse(path.exists())

        undone = self.history.undo_batch()
        self.assertEqual(len(undone), 4)
        for path in batch_files:
            self.assertTrue(path.exists())

        # Одиночная операция до пачки остаётся нетронутой
        self.assertTrue((self.downloads / "Архивы" / "single.zip").exists())
        self.assertEqual(self.history.processed_count(), 1)

    def test_point_undo_entry_and_rule_toggle(self) -> None:
        organizer = FileOrganizer(self.config, self.history)

        file_a = self.downloads / "alpha.zip"
        file_b = self.downloads / "beta.blend"
        file_a.write_bytes(b"zip-alpha")
        file_b.write_bytes(b"blend-beta")

        organizer.organize_file(file_a, kind="downloads")
        organizer.organize_file(file_b, kind="downloads")
        entries = self.history.get_entries(limit=10)
        alpha_entry = next(e for e in entries if e["file_name"] == "alpha.zip")

        undone = self.history.undo_entry(alpha_entry["id"])
        self.assertIsNotNone(undone)
        self.assertTrue(file_a.exists())
        self.assertFalse((self.downloads / "Архивы" / "alpha.zip").exists())
        self.assertTrue((self.downloads / "3D-модели" / "beta.blend").exists())

        # Повторный точечный откат той же записи возвращает None
        self.assertIsNone(self.history.undo_entry(alpha_entry["id"]))

        # Отключение пользовательского правила игнорирует его при классификации
        self.config["custom_rules"][0]["enabled"] = False
        organizer.update_config(self.config)
        file_c = self.downloads / "gamma.blend"
        file_c.write_bytes(b"blend-gamma")
        res_disabled = organizer.organize_file(file_c, kind="downloads")
        self.assertEqual(res_disabled.status, "skipped")
        self.assertTrue(file_c.exists())

    def test_default_watch_paths_missing_screenshots_and_no_startup_sort(self) -> None:
        with tempfile.TemporaryDirectory() as isolated_dir:
            cfg = load_config(Path(isolated_dir) / "missing_config.json")
        self.assertEqual(Path(cfg["downloads_dir"]), Path.home() / "Downloads")
        self.assertEqual(Path(cfg["screenshots_dir"]), Path.home() / "Pictures" / "Screenshots")
        self.assertEqual(DEFAULT_WATCH_DIRS["downloads"], Path.home() / "Downloads")
        self.assertEqual(DEFAULT_WATCH_DIRS["screenshots"], Path.home() / "Pictures" / "Screenshots")

        missing_shots = self.root / "Pictures" / "Screenshots"
        self.config["screenshots_dir"] = str(missing_shots)

        old_file = self.downloads / "existing_before_start.zip"
        old_file.write_bytes(b"old-file")

        errors: list[str] = []
        organizer = FileOrganizer(self.config, self.history)
        watcher = FolderWatcher(organizer, on_error=errors.append)
        try:
            watcher.start()
            self.assertTrue(watcher.is_running)
            self.assertEqual(errors, [])
            self.assertTrue(old_file.exists())
        finally:
            watcher.stop()

    def test_frozen_base_dir_and_resource_path(self) -> None:
        project_root = Path(__file__).resolve().parent.parent
        self.assertEqual(get_base_dir(), project_root)
        self.assertEqual(get_default_config_path(), project_root / "config.json")
        self.assertEqual(get_resource_path(Path("assets") / "app.ico"), project_root / "assets" / "app.ico")

        exe_dir = self.root / "portable_release"
        exe_dir.mkdir(parents=True, exist_ok=True)
        fake_exe = exe_dir / "SmartFilePilot.exe"
        fake_meipass = self.root / "_MEIPASS_tmp"
        fake_meipass.mkdir(parents=True, exist_ok=True)

        with (
            mock.patch.object(sys, "frozen", True, create=True),
            mock.patch.object(sys, "executable", str(fake_exe)),
            mock.patch.object(sys, "_MEIPASS", str(fake_meipass), create=True),
        ):
            self.assertEqual(get_base_dir(), exe_dir.resolve())
            self.assertEqual(get_default_config_path(), exe_dir.resolve() / "config.json")
            self.assertEqual(
                get_resource_path(Path("assets") / "app.ico"),
                fake_meipass / "assets" / "app.ico",
            )

            cfg_to_save = copy.deepcopy(DEFAULT_CONFIG)
            cfg_to_save["mode"] = "manual"
            save_config(cfg_to_save)
            self.assertTrue((exe_dir / "config.json").exists())
            self.assertFalse((fake_meipass / "config.json").exists())
            loaded_cfg = load_config()
            self.assertEqual(loaded_cfg["mode"], "manual")

            frozen_history = HistoryManager()
            self.assertEqual(frozen_history.history_path, exe_dir.resolve() / "history.json")
            frozen_history.record(
                action="move",
                source_path=self.downloads / "demo.txt",
                dest_path=self.downloads / "Документы" / "demo.txt",
                category="Документы",
                size=42,
            )
            self.assertTrue((exe_dir / "history.json").exists())
            self.assertFalse((fake_meipass / "history.json").exists())


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = BASE_DIR / "config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "downloads_dir": str(Path.home() / "Downloads"),
    "screenshots_dir": str(Path.home() / "Pictures" / "Screenshots"),
    "mode": "auto",  # "auto" | "manual"
    "temp_extensions": [".crdownload", ".part", ".tmp", ".opdownload"],
    "categories": {
        "Архивы": {
            "extensions": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"],
            "keywords": [],
        },
        "Установщики": {
            "extensions": [".exe", ".msi", ".msix", ".msixbundle", ".appx", ".dmg", ".pkg"],
            "keywords": ["setup", "installer", "install"],
        },
        "Изображения": {
            "extensions": [
                ".png", ".jpg", ".jpeg", ".bmp",
                ".svg", ".ico", ".tiff", ".tif", ".heic", ".avif",
            ],
            "keywords": [],
        },
        "GIF и анимации": {
            "extensions": [".gif", ".webp"],
            "keywords": [],
        },
        "Документы": {
            "extensions": [
                ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
                ".txt", ".rtf", ".odt", ".ods", ".csv", ".md", ".epub",
            ],
            "keywords": ["invoice", "report", "договор", "счет"],
        },
        "Медиа": {
            "extensions": [
                ".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv",
                ".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus",
            ],
            "keywords": [],
        },
        "Код и скрипты": {
            "extensions": [
                ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".json",
                ".yaml", ".yml", ".xml", ".sql", ".sh", ".ps1", ".bat", ".cmd",
                ".c", ".cpp", ".h", ".hpp", ".cs", ".go", ".rs", ".java", ".lua", ".toml",
            ],
            "keywords": [],
        },
    },
    "custom_rules": [],
    "screenshot_prefixes": {
        "RobloxScreenShot": "Roblox",
        "Minecraft": "Minecraft",
        "Valorant": "Valorant",
        "Genshin": "Genshin Impact",
        "Fortnite": "Fortnite",
        "CS2": "Counter-Strike 2",
        "Counter-Strike": "Counter-Strike 2",
        "GTA": "GTA",
        "Steam": "Steam",
    },
    "process_game_names": {
        "robloxplayerbeta.exe": "Roblox",
        "robloxstudiobeta.exe": "Roblox Studio",
        "javaw.exe": "Minecraft",
        "minecraft.windows.exe": "Minecraft",
        "valorant-win64-shipping.exe": "Valorant",
        "cs2.exe": "Counter-Strike 2",
        "dota2.exe": "Dota 2",
        "genshinimpact.exe": "Genshin Impact",
        "gta5.exe": "GTA V",
        "fortniteclient-win64-shipping.exe": "Fortnite",
    },
}


def normalize_ext(ext: str) -> str:
    cleaned = ext.strip().lower()
    if not cleaned:
        return ""
    return cleaned if cleaned.startswith(".") else f".{cleaned}"


def load_config(path: Path | None = None) -> dict[str, Any]:
    target = path or DEFAULT_CONFIG_PATH
    data = copy.deepcopy(DEFAULT_CONFIG)
    if target.exists():
        try:
            loaded = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for key, value in loaded.items():
                    if key in ("categories", "screenshot_prefixes", "process_game_names") and isinstance(value, dict):
                        data[key] = value
                    else:
                        data[key] = value
        except (OSError, json.JSONDecodeError):
            pass
    return data


def save_config(config: dict[str, Any], path: Path | None = None) -> None:
    target = path or DEFAULT_CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

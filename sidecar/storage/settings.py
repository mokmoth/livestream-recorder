"""Persistent application settings."""
import json
import os
import sys
from pathlib import Path
from loguru import logger

def _get_settings_path() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / ".config"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    path = base / "LivestreamRecorder" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path

def load_settings() -> dict:
    path = _get_settings_path()
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return {}
    return {}

def save_settings(settings: dict) -> None:
    path = _get_settings_path()
    path.write_text(json.dumps(settings, indent=2, ensure_ascii=False))

def get_storage_path() -> str:
    settings = load_settings()
    custom = settings.get("storage_path", "")
    if custom and os.path.isdir(custom):
        return custom
    from storage.file_store import get_default_base_dir
    return get_default_base_dir()

def set_storage_path(path: str) -> None:
    settings = load_settings()
    settings["storage_path"] = path
    save_settings(settings)

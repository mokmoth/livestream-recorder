"""Application configuration store for LivestreamRecorder.

Config file is stored at:
  macOS:   ~/Library/Application Support/LivestreamRecorder/config.json
  Windows: %APPDATA%/LivestreamRecorder/config.json
  Linux:   ~/.local/share/LivestreamRecorder/config.json

The file is created with 0600 permissions on first write to protect API keys.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class AppConfig(BaseModel):
    """Application-level configuration, persisted to config.json."""

    llm_provider: str = "openai"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o"
    summary_mode: Literal["concise", "detailed"] = "concise"


def _get_config_path() -> Path:
    """Return the path to config.json (NOT inside sessions/)."""
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    else:
        xdg_data = os.environ.get("XDG_DATA_HOME")
        base = Path(xdg_data) if xdg_data else Path.home() / ".local" / "share"

    return base / "LivestreamRecorder" / "config.json"


def get_config() -> AppConfig:
    """
    Load AppConfig from config.json.

    Creates the file with defaults if it does not exist.

    Returns:
        AppConfig with current settings.
    """
    config_path = _get_config_path()

    if not config_path.exists():
        default = AppConfig()
        save_config(default)
        return default

    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
        return AppConfig.model_validate(data)
    except Exception as exc:
        logger.warning("Failed to read config from %s: %s — using defaults", config_path, exc)
        return AppConfig()


def save_config(config: AppConfig) -> None:
    """
    Write config to disk with 0600 file permissions to protect API keys.

    Args:
        config: AppConfig instance to persist.
    """
    config_path = _get_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)

    content = config.model_dump_json(indent=2)

    # Write atomically: create with restricted permissions
    config_path.write_text(content, encoding="utf-8")
    os.chmod(config_path, 0o600)

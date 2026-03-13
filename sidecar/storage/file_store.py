"""Session directory and file path helpers."""

import os
import sys
from datetime import datetime
from pathlib import Path


def get_session_dir(base_dir: str, alias: str = "") -> Path:
    """
    Create and return a session directory under base_dir.

    Directory name format: YYYY-MM-DD_HH-mm[_alias]
    The directory is created if it does not already exist.
    """
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    dir_name = f"{timestamp}_{alias}" if alias else timestamp
    session_dir = Path(base_dir) / dir_name
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir


def get_default_base_dir() -> str:
    """
    Return the OS-appropriate application data directory for session storage.

    - macOS:   ~/Library/Application Support/LivestreamRecorder/sessions
    - Windows: %APPDATA%/LivestreamRecorder/sessions
    - Linux:   ~/.local/share/LivestreamRecorder/sessions (fallback)
    """
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            base = Path(appdata)
        else:
            base = Path.home() / "AppData" / "Roaming"
    else:
        # Linux / other POSIX
        xdg_data = os.environ.get("XDG_DATA_HOME")
        base = Path(xdg_data) if xdg_data else Path.home() / ".local" / "share"

    return str(base / "LivestreamRecorder" / "sessions")

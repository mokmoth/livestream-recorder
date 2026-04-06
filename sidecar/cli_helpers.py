"""Shared utilities for the CLI."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

import click
import httpx

SIDECAR_URL = "http://127.0.0.1:8008"
SIDECAR_DIR = Path(__file__).parent


def ensure_sidecar(timeout: int = 30) -> None:
    if _check_health():
        return
    subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=str(SIDECAR_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(timeout):
        if _check_health():
            return
        time.sleep(1)
    raise RuntimeError(f"Sidecar failed to start within {timeout}s")


def _check_health() -> bool:
    try:
        return httpx.get(f"{SIDECAR_URL}/health", timeout=2).status_code == 200
    except Exception:
        return False


def api_get(path: str, params: Optional[dict] = None) -> Any:
    resp = httpx.get(f"{SIDECAR_URL}{path}", params=params, timeout=120)
    resp.raise_for_status()
    return resp.json()


def api_post(path: str, json_body: Optional[dict] = None) -> Any:
    resp = httpx.post(f"{SIDECAR_URL}{path}", json=json_body, timeout=120)
    resp.raise_for_status()
    return resp.json()


def api_delete(path: str) -> Any:
    resp = httpx.delete(f"{SIDECAR_URL}{path}", timeout=30)
    resp.raise_for_status()
    return resp.json()


def resolve_dir_name(name: str, latest: bool = False) -> str:
    if latest or not name:
        recordings = api_get("/recordings")
        if not recordings:
            click.echo("Error: No recordings found", err=True)
            raise SystemExit(1)
        return recordings[0]["dir_name"]
    return name


def format_bytes(n: int) -> str:
    if n == 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB"]
    i = 0
    val = float(n)
    while val >= 1024 and i < len(units) - 1:
        val /= 1024
        i += 1
    return f"{val:.1f} {units[i]}"


def format_duration(seconds: float) -> str:
    m, s = int(seconds) // 60, int(seconds) % 60
    if m >= 60:
        return f"{m // 60}h {m % 60}m {s}s"
    return f"{m}m {s}s"


def format_time(seconds: float) -> str:
    return f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"


def output(data: Any, json_mode: bool, human_fn=None) -> None:
    if json_mode:
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))
    elif human_fn:
        human_fn(data)
    else:
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))


def load_config() -> dict:
    try:
        from storage.settings import load_settings
        return load_settings()
    except Exception:
        return {}

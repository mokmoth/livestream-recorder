# CLI Interface — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a `livestream-recorder` CLI command that wraps the sidecar HTTP API, enabling AI agents to automate the full record → extract → analyze → query workflow.

**Architecture:** A Python CLI using `click` that sends HTTP requests to the sidecar on `http://127.0.0.1:8008`. Auto-starts the sidecar if not running. Supports human-readable text (default) and JSON (`--json`) output. Two new backend endpoints added for CLI needs.

**Tech Stack:** Python 3, click, httpx

---

## File Map

| File | Action | Responsibility |
|------|--------|---------------|
| `sidecar/cli_helpers.py` | Create | Sidecar lifecycle, API client, output formatting |
| `sidecar/cli.py` | Create | All CLI commands via click |
| `sidecar/api/recordings.py` | Modify | Add DELETE endpoint |
| `sidecar/api/session.py` | Modify | Add GET /session/current endpoint |
| `sidecar/tests/test_cli_helpers.py` | Create | CLI helpers tests |
| `sidecar/setup.py` | Create | Package setup with console_scripts entry point |

---

### Task 1: Backend — New API Endpoints

**Files:**
- Modify: `sidecar/api/recordings.py`
- Modify: `sidecar/api/session.py`

- [ ] **Step 1: Add DELETE /recordings/{dir_name} endpoint**

In `sidecar/api/recordings.py`, add after the `dismiss_interrupted` endpoint:

```python
@router.delete("/recordings/{dir_name}")
async def delete_recording(dir_name: str) -> dict:
    """Delete a recording directory and all its data."""
    from storage.file_store import get_active_base_dir
    from pathlib import Path
    import shutil

    base = Path(get_active_base_dir())
    session_dir = base / dir_name
    if not session_dir.exists():
        raise HTTPException(status_code=404, detail=f"Recording '{dir_name}' not found")

    shutil.rmtree(str(session_dir))
    return {"status": "deleted", "dir_name": dir_name}
```

- [ ] **Step 2: Add GET /session/current endpoint**

In `sidecar/api/session.py`, add after the existing endpoints:

```python
@router.get("/current", response_model=None)
async def get_current_session() -> dict:
    """Get current recording status without session_id."""
    for sid, record in _session_manager._sessions.items():
        if record.state == SessionState.recording:
            status = _session_manager.get_status(sid)
            return {
                "recording": True,
                "session_id": sid,
                "state": status.state.value,
                "duration_seconds": status.duration_seconds,
                "file_size_bytes": status.file_size_bytes,
                "cpu_percent": status.cpu_percent,
            }
    return {"recording": False}
```

- [ ] **Step 3: Run tests**

Run: `cd sidecar && python3 -m pytest tests/ -v`
Expected: All pass

- [ ] **Step 4: Commit**

```bash
git add sidecar/api/recordings.py sidecar/api/session.py
git commit -m "feat(cli): add DELETE recording and GET current session endpoints"
```

---

### Task 2: CLI Helpers Module

**Files:**
- Create: `sidecar/cli_helpers.py`
- Create: `sidecar/tests/test_cli_helpers.py`

- [ ] **Step 1: Create cli_helpers.py**

```python
"""Shared utilities for the CLI: sidecar lifecycle, API client, output formatting."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

import httpx

SIDECAR_URL = "http://127.0.0.1:8008"
SIDECAR_DIR = Path(__file__).parent


def ensure_sidecar(timeout: int = 30) -> None:
    """Start sidecar if not running, wait for health check."""
    if _check_health():
        return

    # Start sidecar in background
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
    raise RuntimeError(f"Sidecar failed to start within {timeout}s. Check port 8008.")


def _check_health() -> bool:
    try:
        resp = httpx.get(f"{SIDECAR_URL}/health", timeout=2)
        return resp.status_code == 200
    except Exception:
        return False


def api_get(path: str, params: Optional[dict] = None) -> dict:
    """GET request to sidecar API."""
    resp = httpx.get(f"{SIDECAR_URL}{path}", params=params, timeout=120)
    resp.raise_for_status()
    return resp.json()


def api_post(path: str, json_body: Optional[dict] = None) -> dict:
    """POST request to sidecar API."""
    resp = httpx.post(f"{SIDECAR_URL}{path}", json=json_body, timeout=120)
    resp.raise_for_status()
    return resp.json()


def api_delete(path: str) -> dict:
    """DELETE request to sidecar API."""
    resp = httpx.delete(f"{SIDECAR_URL}{path}", timeout=30)
    resp.raise_for_status()
    return resp.json()


def resolve_dir_name(name_or_latest: str, latest_flag: bool = False) -> str:
    """Resolve a recording dir name, handling --latest flag."""
    if latest_flag or name_or_latest == "--latest":
        recordings = api_get("/recordings")
        if not recordings:
            raise click_error("No recordings found")
        return recordings[0]["dir_name"]
    return name_or_latest


def click_error(msg: str) -> SystemExit:
    """Print error to stderr and exit."""
    import click
    click.echo(f"Error: {msg}", err=True)
    raise SystemExit(1)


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
    m = int(seconds) // 60
    s = int(seconds) % 60
    if m > 60:
        h = m // 60
        m = m % 60
        return f"{h}h {m}m {s}s"
    return f"{m}m {s}s"


def format_time(seconds: float) -> str:
    m = int(seconds) // 60
    s = int(seconds) % 60
    return f"{m:02d}:{s:02d}"


def output(data: Any, json_mode: bool, human_fn=None) -> None:
    """Output data in JSON or human-readable format."""
    import click
    if json_mode:
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))
    elif human_fn:
        human_fn(data)
    else:
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))
```

- [ ] **Step 2: Create test file**

```python
"""Tests for CLI helpers."""
from cli_helpers import format_bytes, format_duration, format_time

def test_format_bytes():
    assert format_bytes(0) == "0 B"
    assert "KB" in format_bytes(2048)
    assert "MB" in format_bytes(1048576)

def test_format_duration():
    assert format_duration(65) == "1m 5s"
    assert format_duration(3665) == "1h 1m 5s"

def test_format_time():
    assert format_time(65) == "01:05"
    assert format_time(0) == "00:00"
```

- [ ] **Step 3: Run tests**

Run: `cd sidecar && python3 -m pytest tests/test_cli_helpers.py -v`

- [ ] **Step 4: Commit**

```bash
git add sidecar/cli_helpers.py sidecar/tests/test_cli_helpers.py
git commit -m "feat(cli): CLI helpers — sidecar lifecycle, API client, formatting"
```

---

### Task 3: CLI Commands — Core (health, start, stop, status, wait)

**Files:**
- Create: `sidecar/cli.py`

- [ ] **Step 1: Create cli.py with core commands**

```python
"""LiveStream Recorder CLI — command-line interface for AI agents and humans."""

import sys
import time

import click

from cli_helpers import (
    ensure_sidecar, api_get, api_post, resolve_dir_name,
    format_bytes, format_duration, format_time, output,
)


@click.group()
@click.option("--json", "json_mode", is_flag=True, default=False, help="Output in JSON format")
@click.pass_context
def cli(ctx, json_mode):
    """LiveStream Recorder — record, extract, and analyze livestream content."""
    ctx.ensure_object(dict)
    ctx.obj["json"] = json_mode


@cli.command()
@click.pass_context
def health(ctx):
    """Check sidecar status."""
    try:
        ensure_sidecar()
        data = api_get("/health")
        output(data, ctx.obj["json"], lambda d: click.echo(f"Sidecar: running (port 8008)"))
    except Exception as e:
        output({"status": "unavailable", "error": str(e)}, ctx.obj["json"],
               lambda d: click.echo(f"Sidecar: unavailable — {e}", err=True))
        sys.exit(1)


@cli.command()
@click.option("--region", required=True, help="Capture region: LEFT,TOP,WIDTH,HEIGHT")
@click.option("--fps", default=15, help="Frames per second (default: 15)")
@click.option("--device", default=0, type=int, help="Audio device index (default: 0)")
@click.option("--analysis/--no-analysis", default=False, help="Enable content analysis")
@click.option("--asr-mode", default="auto", type=click.Choice(["cloud", "local", "auto"]))
@click.option("--content-type", default="auto", type=click.Choice(["auto", "ecommerce", "education", "custom"]))
@click.option("--custom-prompt", default="", help="Custom analysis prompt")
@click.option("--auto-analyze/--no-auto-analyze", default=True)
@click.pass_context
def start(ctx, region, fps, device, analysis, asr_mode, content_type, custom_prompt, auto_analyze):
    """Start a recording session."""
    ensure_sidecar()
    parts = [int(x) for x in region.split(",")]
    if len(parts) != 4:
        click.echo("Error: --region must be LEFT,TOP,WIDTH,HEIGHT", err=True)
        sys.exit(1)

    # Load API config from settings
    settings = {}
    try:
        settings = api_get("/settings/storage-path")
    except Exception:
        pass

    # Load config keys from sidecar settings
    config_keys = {}
    try:
        from storage.settings import load_settings
        config_keys = load_settings()
    except Exception:
        pass

    body = {
        "region": {"left": parts[0], "top": parts[1], "width": parts[2], "height": parts[3]},
        "fps": fps,
        "audio_device_index": device,
        "enable_analysis": analysis,
        "asr_mode": asr_mode,
        "content_type": content_type,
        "custom_prompt": custom_prompt,
        "auto_analyze": auto_analyze,
        "api_base_url": config_keys.get("api_base_url", ""),
        "api_key": config_keys.get("api_key", ""),
        "api_model": config_keys.get("api_model", ""),
        "asr_app_key": config_keys.get("asr_app_key", ""),
        "asr_access_key": config_keys.get("asr_access_key", ""),
        "whisper_model": config_keys.get("whisper_model", "base"),
    }

    data = api_post("/session/start", body)
    output(data, ctx.obj["json"], lambda d: click.echo(
        f"Recording started: {d['session_id']}"
    ))


@cli.command()
@click.pass_context
def stop(ctx):
    """Stop the current recording."""
    ensure_sidecar()
    current = api_get("/session/current")
    if not current.get("recording"):
        click.echo("Error: No active recording", err=True)
        sys.exit(1)

    data = api_post(f"/session/{current['session_id']}/stop")
    output(data, ctx.obj["json"], lambda d: click.echo(
        f"Recording stopped: {d['session_id']} ({format_duration(d.get('duration_seconds', 0))}, {format_bytes(d.get('file_size_bytes', 0))})"
    ))


@cli.command()
@click.pass_context
def status(ctx):
    """Show current recording status."""
    ensure_sidecar()
    data = api_get("/session/current")
    output(data, ctx.obj["json"], lambda d: (
        click.echo(f"State: recording\nSession: {d['session_id']}\nDuration: {format_duration(d['duration_seconds'])}\nSize: {format_bytes(d['file_size_bytes'])}\nCPU: {d['cpu_percent']}%")
        if d.get("recording") else click.echo("State: idle")
    ))


@cli.command()
@click.argument("dir_name", default="")
@click.option("--latest", is_flag=True, help="Use most recent recording")
@click.option("--timeout", default=600, help="Max wait time in seconds (default: 600)")
@click.option("--poll-interval", default=3, help="Poll interval in seconds (default: 3)")
@click.pass_context
def wait(ctx, dir_name, latest, timeout, poll_interval):
    """Wait for background processing to complete."""
    ensure_sidecar()
    target = resolve_dir_name(dir_name, latest)

    start_time = time.time()
    while True:
        elapsed = time.time() - start_time
        if elapsed > timeout:
            click.echo(f"Timeout after {timeout}s", err=True)
            sys.exit(2)

        data = api_get(f"/recordings/{target}/detail")
        # Check extraction status
        extraction_done = True
        if "transcripts" in data:
            # Check via recordings list for extraction_status
            recordings = api_get("/recordings")
            for r in recordings:
                if r["dir_name"] == target:
                    for s in r.get("extraction_status", []):
                        if s["status"] == "running":
                            extraction_done = False
                    break

        # Check analysis status
        analysis_status = data.get("analysis_meta", {})
        analysis_done = analysis_status.get("status") in (None, "done", "error", "partial") if analysis_status else True

        if extraction_done and analysis_done:
            result = {"status": "complete", "dir_name": target,
                      "analysis": analysis_status.get("status") if analysis_status else None}
            output(result, ctx.obj["json"], lambda d: click.echo(
                f"Processing complete: {d['dir_name']} (analysis: {d.get('analysis', 'none')})"
            ))
            return

        if not ctx.obj["json"]:
            click.echo(f"  Waiting... ({int(elapsed)}s elapsed)", err=True)
        time.sleep(poll_interval)


if __name__ == "__main__":
    cli()
```

- [ ] **Step 2: Test basic commands work**

```bash
cd sidecar && python3 cli.py health
python3 cli.py --json health
python3 cli.py status
python3 cli.py list  # Will fail — not yet implemented
```

- [ ] **Step 3: Commit**

```bash
git add sidecar/cli.py
git commit -m "feat(cli): core commands — health, start, stop, status, wait"
```

---

### Task 4: CLI Commands — Data (list, detail, search, report, analyze)

**Files:**
- Modify: `sidecar/cli.py`

- [ ] **Step 1: Add data commands**

Add to `sidecar/cli.py`:

```python
@cli.command("list")
@click.pass_context
def list_recordings(ctx):
    """List all recordings."""
    ensure_sidecar()
    data = api_get("/recordings")
    def human(recordings):
        if not recordings:
            click.echo("No recordings found")
            return
        for r in recordings:
            ext = " ".join(f"{s['pipeline']}:{s['status']}" for s in r.get("extraction_status", []))
            analysis = r.get("analysis_status") or "-"
            click.echo(f"  {r['dir_name']}  video:{format_bytes(r['video_size_bytes'])}  audio:{format_bytes(r['audio_size_bytes'])}  segments:{r.get('segment_count',0)}  extraction:[{ext}]  analysis:{analysis}")
    output(data, ctx.obj["json"], human)


@cli.command()
@click.argument("dir_name", default="")
@click.option("--latest", is_flag=True, help="Use most recent recording")
@click.option("--type", "data_type", default="all", type=click.Choice(["all", "transcripts", "keyframes", "analysis"]))
@click.pass_context
def detail(ctx, dir_name, latest, data_type):
    """Show complete extraction and analysis data."""
    ensure_sidecar()
    target = resolve_dir_name(dir_name, latest)
    data = api_get(f"/recordings/{target}/detail")

    def human(d):
        if data_type in ("all", "transcripts"):
            click.echo("=== Transcripts ===")
            for t in d.get("transcripts", []):
                if t["text"]:
                    click.echo(f"  [{format_time(t['start_time'])}-{format_time(t['end_time'])}] {t['text']}")

        if data_type in ("all", "keyframes"):
            click.echo("\n=== Keyframes ===")
            for k in d.get("keyframes", []):
                click.echo(f"  [{format_time(k['timestamp'])}] {k.get('image_path', '')}")
                if k.get("ocr_text"):
                    click.echo(f"    OCR: {k['ocr_text'][:100]}")

        if data_type in ("all", "analysis"):
            meta = d.get("analysis_meta")
            if meta:
                click.echo(f"\n=== Analysis ({meta.get('content_type', '?')}, {meta.get('status', '?')}) ===")
                if meta.get("full_summary"):
                    click.echo(f"  Summary: {meta['full_summary'][:300]}")
            for seg in d.get("analysis_segments", []):
                click.echo(f"  [{format_time(seg['start_time'])}-{format_time(seg['end_time'])}] {seg['summary'][:100]}")

    output(data, ctx.obj["json"], human)


@cli.command()
@click.argument("keyword")
@click.pass_context
def search(ctx, keyword):
    """Search across all recordings."""
    ensure_sidecar()
    data = api_get("/recordings/search", {"q": keyword})

    def human(d):
        results = d.get("results", [])
        if not results:
            click.echo("No results found")
            return
        for group in results:
            click.echo(f"\n{group['dir_name']} ({len(group['matches'])} matches):")
            for m in group["matches"][:10]:
                click.echo(f"  [{format_time(m['timestamp'])}] [{m['source']}] {m['text'][:80]}")

    output(data, ctx.obj["json"], human)


@cli.command()
@click.argument("dir_name", default="")
@click.option("--latest", is_flag=True)
@click.option("--open", "open_report", is_flag=True, help="Open with system app")
@click.pass_context
def report(ctx, dir_name, latest, open_report):
    """Show or open the analysis report."""
    ensure_sidecar()
    target = resolve_dir_name(dir_name, latest)
    data = api_get(f"/recordings/{target}/detail")

    report_dir = data.get("dir_path", "")
    import os
    report_path = os.path.join(report_dir, "analysis_report.md") if report_dir else ""

    if not report_path or not os.path.exists(report_path):
        click.echo("Error: No analysis report found. Run 'analyze' first.", err=True)
        sys.exit(1)

    if open_report:
        import subprocess
        subprocess.run(["open", report_path])
        click.echo(f"Opened: {report_path}")
    else:
        if ctx.obj["json"]:
            output({"path": report_path, "content": open(report_path).read()}, True)
        else:
            click.echo(open(report_path).read())


@cli.command()
@click.argument("dir_name", default="")
@click.option("--latest", is_flag=True)
@click.option("--content-type", default="auto")
@click.option("--custom-prompt", default="")
@click.pass_context
def analyze(ctx, dir_name, latest, content_type, custom_prompt):
    """Trigger content analysis."""
    ensure_sidecar()
    target = resolve_dir_name(dir_name, latest)

    # Load API config
    config_keys = {}
    try:
        from storage.settings import load_settings
        config_keys = load_settings()
    except Exception:
        pass

    data = api_post(f"/recordings/analyze", {
        "dir_path": api_get(f"/recordings/{target}/detail")["dir_path"],
        "api_base_url": config_keys.get("api_base_url", ""),
        "api_key": config_keys.get("api_key", ""),
        "api_model": config_keys.get("api_model", ""),
        "content_type": content_type,
        "custom_prompt": custom_prompt,
    })
    output(data, ctx.obj["json"], lambda d: click.echo(f"Analysis triggered for {target}"))
```

- [ ] **Step 2: Commit**

```bash
git add sidecar/cli.py
git commit -m "feat(cli): data commands — list, detail, search, report, analyze"
```

---

### Task 5: CLI Commands — Utilities (devices, config, delete, disk)

**Files:**
- Modify: `sidecar/cli.py`

- [ ] **Step 1: Add utility commands**

Add to `sidecar/cli.py`:

```python
@cli.command()
@click.pass_context
def devices(ctx):
    """List available audio devices."""
    ensure_sidecar()
    data = api_get("/devices/audio")
    def human(devs):
        for d in devs:
            click.echo(f"  [{d['index']}] {d['name']}")
    output(data, ctx.obj["json"], human)


@cli.command()
@click.argument("action", type=click.Choice(["get", "set"]))
@click.argument("key", default="")
@click.argument("value", default="")
@click.pass_context
def config(ctx, action, key, value):
    """View or set configuration."""
    from storage.settings import load_settings, save_settings

    settings = load_settings()

    if action == "get":
        if key:
            val = settings.get(key, "")
            output({key: val}, ctx.obj["json"], lambda d: click.echo(f"{key} = {val}"))
        else:
            # Show all settings (mask secrets)
            display = dict(settings)
            for secret_key in ("api_key", "asr_access_key"):
                if secret_key in display and display[secret_key]:
                    display[secret_key] = display[secret_key][:4] + "****"
            output(display, ctx.obj["json"], lambda d: [click.echo(f"  {k} = {v}") for k, v in d.items()])

    elif action == "set":
        if not key:
            click.echo("Error: KEY required for 'set'", err=True)
            sys.exit(1)
        # Accept value from stdin if value is "-"
        if value == "-":
            value = sys.stdin.readline().strip()
        settings[key] = value
        save_settings(settings)
        masked = value[:4] + "****" if key in ("api_key", "asr_access_key") else value
        output({"key": key, "status": "set"}, ctx.obj["json"],
               lambda d: click.echo(f"Set {key} = {masked}"))


@cli.command()
@click.argument("dir_name")
@click.option("--confirm", is_flag=True, help="Skip confirmation (for non-interactive use)")
@click.pass_context
def delete(ctx, dir_name, confirm):
    """Delete a recording."""
    ensure_sidecar()
    if not confirm:
        if not sys.stdin.isatty():
            click.echo("Error: Use --confirm for non-interactive deletion", err=True)
            sys.exit(1)
        if not click.confirm(f"Delete recording '{dir_name}' and all its data?"):
            click.echo("Cancelled")
            return

    data = api_delete(f"/recordings/{dir_name}")
    output(data, ctx.obj["json"], lambda d: click.echo(f"Deleted: {dir_name}"))


@cli.command()
@click.pass_context
def disk(ctx):
    """Show storage information."""
    ensure_sidecar()
    data = api_get("/settings/storage-path")
    import shutil
    usage = shutil.disk_usage(data["path"])
    result = {
        "path": data["path"],
        "total_gb": round(usage.total / (1024**3), 2),
        "free_gb": round(usage.free / (1024**3), 2),
        "used_percent": round((usage.used / usage.total) * 100, 1),
    }
    output(result, ctx.obj["json"], lambda d: click.echo(
        f"Path: {d['path']}\nTotal: {d['total_gb']} GB\nFree: {d['free_gb']} GB\nUsed: {d['used_percent']}%"
    ))
```

- [ ] **Step 2: Commit**

```bash
git add sidecar/cli.py
git commit -m "feat(cli): utility commands — devices, config, delete, disk"
```

---

### Task 6: Package Setup + Install Script

**Files:**
- Create: `sidecar/setup.py`

- [ ] **Step 1: Create setup.py for pip install**

```python
from setuptools import setup, find_packages

setup(
    name="livestream-recorder",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "click>=8.0",
        "httpx>=0.27",
    ],
    entry_points={
        "console_scripts": [
            "livestream-recorder=cli:cli",
        ],
    },
)
```

- [ ] **Step 2: Test installation**

```bash
cd sidecar && pip3 install -e . 2>&1 | tail -3
livestream-recorder --help
livestream-recorder health
livestream-recorder --json devices
```

- [ ] **Step 3: Commit**

```bash
git add sidecar/setup.py
git commit -m "feat(cli): package setup with console_scripts entry point"
```

---

### Task 7: Integration Test

- [ ] **Step 1: Run all Python tests**

```bash
cd sidecar && python3 -m pytest tests/ -v
```

- [ ] **Step 2: Test full CLI workflow**

```bash
# Health check
livestream-recorder health
livestream-recorder --json health

# Devices
livestream-recorder devices

# Config
livestream-recorder config set api_base_url "https://ark.cn-beijing.volces.com/api/coding/v3"
livestream-recorder config get

# Disk
livestream-recorder disk

# List recordings
livestream-recorder list
livestream-recorder --json list

# Detail (latest)
livestream-recorder detail --latest
livestream-recorder --json detail --latest

# Search
livestream-recorder search "牛仔裤"
livestream-recorder --json search "牛仔裤"

# Report
livestream-recorder report --latest
```

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "feat(cli): CLI interface complete with all 14 commands"
```

# CLI Interface — Design Spec

## Context

LiveStream Recorder is a Tauri desktop app with a Python FastAPI sidecar. All functionality is accessible via HTTP API on port 8008. A CLI interface will enable AI agents (Claude Code, OpenClaw, etc.) to programmatically control the application for automated livestream recording and analysis.

## Goals

- Provide a `livestream-recorder` CLI command that wraps the sidecar HTTP API
- Enable AI agents to fully automate the record → extract → analyze → query workflow
- Auto-manage sidecar lifecycle (start if not running, connect if already running)
- Support both human-readable and JSON output formats

## Sidecar Lifecycle

- On any CLI command, check if sidecar is running on port 8008 (HTTP health check)
- If not running → start sidecar process in background, wait for health check to pass (up to 30s)
- If already running (GUI app open, or previous CLI session) → connect directly
- Sidecar stays running after CLI commands complete (no auto-shutdown)

## Output Format

- Default: human-readable text to stdout
- `--json` global flag: JSON to stdout
- Errors: always to stderr
- Exit codes: 0 = success, 1 = error, 2 = timeout (for `wait`)

## Commands

### `livestream-recorder health`

Check sidecar status.

Output: sidecar version, port, status (running/starting/unavailable)

### `livestream-recorder start`

Start a recording session.

Options:
- `--region LEFT,TOP,WIDTH,HEIGHT` (required)
- `--fps N` (default: 15)
- `--device INDEX` (audio device index, default: 0)
- `--analysis` (enable content extraction + analysis)
- `--asr-mode cloud|local|auto` (default: auto)
- `--content-type auto|ecommerce|education|custom` (default: auto)
- `--custom-prompt "text"` (optional analysis instructions)
- `--auto-analyze` / `--no-auto-analyze` (default: auto-analyze)

Output: session_id, session directory name

### `livestream-recorder stop`

Stop the current recording.

Output: session_id, duration, file size

### `livestream-recorder status`

Show current recording status.

Output: state (recording/idle), session_id, duration, file size, CPU usage

### `livestream-recorder wait [DIR_NAME|--latest]`

Block until background processing (ASR + analysis) completes for a recording.

Options:
- `--timeout SECONDS` (default: 600)
- `--poll-interval SECONDS` (default: 3)

Behavior: polls extraction_status + analysis_meta every N seconds. Exits when all pipelines are done/error. Exit code 2 on timeout.

Output: final status summary (extraction done, analysis done/partial/error)

### `livestream-recorder list`

List all recordings.

Output: table with dir_name, created_at, video size, audio size, segment count, extraction status, analysis status

### `livestream-recorder detail [DIR_NAME|--latest]`

Show complete extraction and analysis data for a recording.

Options:
- `--type all|transcripts|keyframes|analysis` (default: all)
- `--from SECONDS` / `--to SECONDS` (time range filter)

Output: transcripts with timestamps, keyframe paths + OCR text, analysis segments with summaries and key info

### `livestream-recorder analyze [DIR_NAME|--latest]`

Trigger content analysis.

Options:
- `--content-type auto|ecommerce|education|custom`
- `--custom-prompt "text"`

Output: status (started)

### `livestream-recorder search KEYWORD`

Search across all recordings.

Output: grouped results with dir_name, timestamp, source (transcript/ocr/analysis), matched text snippet

### `livestream-recorder report [DIR_NAME|--latest]`

Show or open the analysis report.

Options:
- `--open` (open with system default app)
- Without `--open`: print report path, or print report content to stdout

### `livestream-recorder devices`

List available audio input devices.

Output: index, device name

### `livestream-recorder config [SUBCOMMAND]`

Manage configuration.

Subcommands:
- `config get` — show all current settings
- `config set KEY VALUE` — set a config value
- `config get KEY` — show a specific value

Supported keys: `storage-path`, `api-base-url`, `api-key`, `api-model`, `asr-app-key`, `asr-access-key`, `asr-mode`, `whisper-model`

Note: `config set api-key VALUE` and `config set asr-access-key VALUE` should accept input from stdin as well (to avoid secrets in shell history).

### `livestream-recorder delete DIR_NAME`

Delete a recording and all its data.

Options:
- `--confirm` (skip confirmation prompt, needed for non-interactive/agent use)

Output: confirmation of deletion

### `livestream-recorder disk`

Show storage information.

Output: storage path, total space, free space, percentage used

## Implementation

### Technology

- Python CLI using `click` library (clean subcommand structure, built-in help)
- HTTP client: `httpx` (already a project dependency)
- Entry point: `sidecar/cli.py` → installed as `livestream-recorder` console script

### File Structure

- `sidecar/cli.py` — main CLI entry point with all commands
- `sidecar/cli_helpers.py` — shared utilities (sidecar lifecycle, output formatting, API client)

### Sidecar Auto-Start

```python
def ensure_sidecar():
    """Start sidecar if not running, wait for health check."""
    try:
        httpx.get("http://127.0.0.1:8008/health", timeout=2)
        return  # Already running
    except:
        pass
    # Start sidecar in background
    subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=SIDECAR_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # Wait for health
    for _ in range(30):
        try:
            httpx.get("http://127.0.0.1:8008/health", timeout=2)
            return
        except:
            time.sleep(1)
    raise RuntimeError("Sidecar failed to start")
```

### Backend Changes

New API endpoints needed:
- `DELETE /recordings/{dir_name}` — delete a recording directory
- `GET /session/current` — get current recording status without session_id (for CLI `status` command)

### Installation

Two installation methods:
1. **pip install:** `pip install -e ./sidecar` (development) or bundled in the .app
2. **Bundled with .app:** symlink or shell wrapper in `/usr/local/bin/livestream-recorder` pointing to the CLI inside the .app bundle

For the .app bundle, the build script creates:
```bash
#!/bin/bash
# /usr/local/bin/livestream-recorder
APP="/Applications/LiveStream Recorder.app"
exec "$APP/Contents/MacOS/sidecar-build/sidecar/python" "$APP/Contents/Resources/cli.py" "$@"
```

Or simpler: the CLI is a standalone Python script that only needs `httpx` and `click`, connecting to the sidecar on localhost:8008.

## AI Agent Usage Example

```bash
# Agent checks environment
livestream-recorder health --json
livestream-recorder disk --json
livestream-recorder devices --json

# Agent configures (first time)
echo "sk-xxx" | livestream-recorder config set api-key -
livestream-recorder config set asr-app-key 12345
echo "token-xxx" | livestream-recorder config set asr-access-key -

# Agent opens browser to livestream (via computer use)
# Agent identifies video region coordinates

# Start recording
livestream-recorder start --region 100,200,1280,720 --device 0 --analysis --json

# Wait for desired duration
sleep 3600

# Stop and wait for processing
livestream-recorder stop --json
livestream-recorder wait --latest --timeout 1200 --json

# Get results
livestream-recorder detail --latest --json
livestream-recorder report --latest
```

## Error Handling

- Sidecar not starting: clear error message with troubleshooting hints
- No active recording when stop/status called: exit code 1 with message
- Recording already active when start called: exit code 1 with message
- API connection failures: retry once, then error
- `wait` timeout: exit code 2, output partial status
- `delete` without `--confirm` in non-TTY: error (safety for scripts)

## Out of Scope

- GUI-less screen region selection (agent uses its own computer use capability)
- Scheduled/cron recording (agent handles scheduling)
- Multi-session parallel recording

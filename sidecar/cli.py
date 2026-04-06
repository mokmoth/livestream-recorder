"""LiveStream Recorder CLI."""

import os
import shutil
import sys
import time

import click

from cli_helpers import (
    ensure_sidecar, api_get, api_post, api_delete, resolve_dir_name,
    format_bytes, format_duration, format_time, output, load_config,
)


@click.group()
@click.option("--json", "json_mode", is_flag=True, default=False, help="JSON output")
@click.pass_context
def cli(ctx, json_mode):
    """LiveStream Recorder — record, extract, and analyze livestream content."""
    ctx.ensure_object(dict)
    ctx.obj["json"] = json_mode


# === Core Commands ===

@cli.command()
@click.pass_context
def health(ctx):
    """Check sidecar status."""
    try:
        ensure_sidecar()
        data = api_get("/health")
        output(data, ctx.obj["json"], lambda d: click.echo("Sidecar: running (port 8008)"))
    except Exception as e:
        output({"status": "unavailable", "error": str(e)}, ctx.obj["json"],
               lambda d: click.echo(f"Sidecar: unavailable — {e}", err=True))
        sys.exit(1)


@cli.command()
@click.option("--region", required=True, help="LEFT,TOP,WIDTH,HEIGHT")
@click.option("--fps", default=15, type=int)
@click.option("--device", default=0, type=int, help="Audio device index")
@click.option("--analysis/--no-analysis", default=False)
@click.option("--asr-mode", default="auto", type=click.Choice(["cloud", "local", "auto"]))
@click.option("--content-type", default="auto", type=click.Choice(["auto", "ecommerce", "education", "custom"]))
@click.option("--custom-prompt", default="")
@click.option("--auto-analyze/--no-auto-analyze", default=True)
@click.pass_context
def start(ctx, region, fps, device, analysis, asr_mode, content_type, custom_prompt, auto_analyze):
    """Start recording."""
    ensure_sidecar()
    parts = [int(x) for x in region.split(",")]
    if len(parts) != 4:
        click.echo("Error: --region must be LEFT,TOP,WIDTH,HEIGHT", err=True)
        sys.exit(1)
    cfg = load_config()
    body = {
        "region": {"left": parts[0], "top": parts[1], "width": parts[2], "height": parts[3]},
        "fps": fps, "audio_device_index": device, "enable_analysis": analysis,
        "asr_mode": asr_mode, "content_type": content_type, "custom_prompt": custom_prompt,
        "auto_analyze": auto_analyze,
        "api_base_url": cfg.get("api_base_url", ""), "api_key": cfg.get("api_key", ""),
        "api_model": cfg.get("api_model", ""),
        "asr_app_key": cfg.get("asr_app_key", ""), "asr_access_key": cfg.get("asr_access_key", ""),
        "whisper_model": cfg.get("whisper_model", "base"),
    }
    data = api_post("/session/start", body)
    output(data, ctx.obj["json"], lambda d: click.echo(f"Recording started: {d['session_id']}"))


@cli.command()
@click.pass_context
def stop(ctx):
    """Stop current recording."""
    ensure_sidecar()
    current = api_get("/session/current")
    if not current.get("recording"):
        click.echo("Error: No active recording", err=True)
        sys.exit(1)
    data = api_post(f"/session/{current['session_id']}/stop")
    output(data, ctx.obj["json"], lambda d: click.echo(
        f"Stopped: {d['session_id']} ({format_duration(d.get('duration_seconds', 0))}, {format_bytes(d.get('file_size_bytes', 0))})"
    ))


@cli.command()
@click.pass_context
def status(ctx):
    """Show current recording status."""
    ensure_sidecar()
    data = api_get("/session/current")
    def human(d):
        if d.get("recording"):
            click.echo(f"State: recording\nSession: {d['session_id']}\nDuration: {format_duration(d['duration_seconds'])}\nSize: {format_bytes(d['file_size_bytes'])}\nCPU: {d['cpu_percent']}%")
        else:
            click.echo("State: idle")
    output(data, ctx.obj["json"], human)


@cli.command("wait")
@click.argument("dir_name", default="")
@click.option("--latest", is_flag=True)
@click.option("--timeout", default=600, type=int)
@click.option("--poll-interval", default=3, type=int)
@click.pass_context
def wait_cmd(ctx, dir_name, latest, timeout, poll_interval):
    """Wait for processing to complete."""
    ensure_sidecar()
    target = resolve_dir_name(dir_name, latest)
    t0 = time.time()
    while True:
        elapsed = time.time() - t0
        if elapsed > timeout:
            click.echo(f"Timeout after {timeout}s", err=True)
            sys.exit(2)
        recordings = api_get("/recordings")
        rec = next((r for r in recordings if r["dir_name"] == target), None)
        if not rec:
            click.echo(f"Error: Recording '{target}' not found", err=True)
            sys.exit(1)
        ext_running = any(s["status"] == "running" for s in rec.get("extraction_status", []))
        analysis_running = rec.get("analysis_status") == "running"
        if not ext_running and not analysis_running:
            result = {"status": "complete", "dir_name": target, "analysis": rec.get("analysis_status")}
            output(result, ctx.obj["json"], lambda d: click.echo(f"Complete: {d['dir_name']} (analysis: {d.get('analysis', 'none')})"))
            return
        if not ctx.obj["json"]:
            click.echo(f"  Waiting... ({int(elapsed)}s)", err=True)
        time.sleep(poll_interval)


# === Data Commands ===

@cli.command("list")
@click.pass_context
def list_cmd(ctx):
    """List all recordings."""
    ensure_sidecar()
    data = api_get("/recordings")
    def human(recs):
        if not recs:
            click.echo("No recordings found")
            return
        for r in recs:
            ext = " ".join(f"{s['pipeline']}:{s['status']}" for s in r.get("extraction_status", []))
            click.echo(f"  {r['dir_name']}  video:{format_bytes(r['video_size_bytes'])}  audio:{format_bytes(r['audio_size_bytes'])}  segments:{r.get('segment_count',0)}  [{ext}]  analysis:{r.get('analysis_status') or '-'}")
    output(data, ctx.obj["json"], human)


@cli.command()
@click.argument("dir_name", default="")
@click.option("--latest", is_flag=True)
@click.option("--type", "data_type", default="all", type=click.Choice(["all", "transcripts", "keyframes", "analysis"]))
@click.pass_context
def detail(ctx, dir_name, latest, data_type):
    """Show extraction and analysis data."""
    ensure_sidecar()
    target = resolve_dir_name(dir_name, latest)
    data = api_get(f"/recordings/{target}/detail")
    def human(d):
        if data_type in ("all", "transcripts"):
            click.echo("=== Transcripts ===")
            for t in d.get("transcripts", []):
                if t.get("text"):
                    click.echo(f"  [{format_time(t['start_time'])}-{format_time(t['end_time'])}] {t['text']}")
        if data_type in ("all", "keyframes"):
            click.echo("\n=== Keyframes ===")
            for k in d.get("keyframes", []):
                click.echo(f"  [{format_time(k['timestamp'])}] {os.path.basename(k.get('image_path', ''))}")
                if k.get("ocr_text"):
                    click.echo(f"    OCR: {k['ocr_text'][:100]}")
        if data_type in ("all", "analysis"):
            meta = d.get("analysis_meta")
            if meta:
                click.echo(f"\n=== Analysis ({meta.get('content_type','?')}, {meta.get('status','?')}) ===")
                if meta.get("full_summary"):
                    click.echo(f"  {meta['full_summary'][:500]}")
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
        if not d.get("results"):
            click.echo("No results found")
            return
        for g in d["results"]:
            click.echo(f"\n{g['dir_name']} ({len(g['matches'])} matches):")
            for m in g["matches"][:10]:
                click.echo(f"  [{format_time(m['timestamp'])}] [{m['source']}] {m['text'][:80]}")
    output(data, ctx.obj["json"], human)


@cli.command()
@click.argument("dir_name", default="")
@click.option("--latest", is_flag=True)
@click.option("--open", "open_it", is_flag=True, help="Open with system app")
@click.pass_context
def report(ctx, dir_name, latest, open_it):
    """Show or open analysis report."""
    ensure_sidecar()
    target = resolve_dir_name(dir_name, latest)
    data = api_get(f"/recordings/{target}/detail")
    report_dir = data.get("dir_path", "")
    report_path = os.path.join(report_dir, "analysis_report.md") if report_dir else ""
    if not report_path or not os.path.exists(report_path):
        click.echo("Error: No report found. Run 'analyze' first.", err=True)
        sys.exit(1)
    if open_it:
        import subprocess as sp
        sp.run(["open", report_path])
        click.echo(f"Opened: {report_path}")
    elif ctx.obj["json"]:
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
    detail = api_get(f"/recordings/{target}/detail")
    cfg = load_config()
    data = api_post("/recordings/analyze", {
        "dir_path": detail["dir_path"],
        "api_base_url": cfg.get("api_base_url", ""), "api_key": cfg.get("api_key", ""),
        "api_model": cfg.get("api_model", ""),
        "content_type": content_type, "custom_prompt": custom_prompt,
    })
    output(data, ctx.obj["json"], lambda d: click.echo(f"Analysis triggered: {target}"))


# === Utility Commands ===

@cli.command()
@click.pass_context
def devices(ctx):
    """List audio devices."""
    ensure_sidecar()
    data = api_get("/devices/audio")
    output(data, ctx.obj["json"], lambda devs: [click.echo(f"  [{d['index']}] {d['name']}") for d in devs])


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
            output({key: settings.get(key, "")}, ctx.obj["json"], lambda d: click.echo(f"{key} = {settings.get(key, '')}"))
        else:
            display = dict(settings)
            for sk in ("api_key", "asr_access_key"):
                if sk in display and display[sk]:
                    display[sk] = display[sk][:4] + "****"
            output(display, ctx.obj["json"], lambda d: [click.echo(f"  {k} = {v}") for k, v in d.items()])
    elif action == "set":
        if not key:
            click.echo("Error: KEY required", err=True)
            sys.exit(1)
        if value == "-":
            value = sys.stdin.readline().strip()
        settings[key] = value
        save_settings(settings)
        masked = value[:4] + "****" if key in ("api_key", "asr_access_key") else value
        output({"key": key, "status": "set"}, ctx.obj["json"], lambda d: click.echo(f"Set {key} = {masked}"))


@cli.command()
@click.argument("dir_name")
@click.option("--confirm", is_flag=True, help="Skip confirmation")
@click.pass_context
def delete(ctx, dir_name, confirm):
    """Delete a recording."""
    ensure_sidecar()
    if not confirm:
        if not sys.stdin.isatty():
            click.echo("Error: Use --confirm for non-interactive deletion", err=True)
            sys.exit(1)
        if not click.confirm(f"Delete '{dir_name}' and all its data?"):
            click.echo("Cancelled")
            return
    data = api_delete(f"/recordings/{dir_name}")
    output(data, ctx.obj["json"], lambda d: click.echo(f"Deleted: {dir_name}"))


@cli.command()
@click.pass_context
def disk(ctx):
    """Show storage information."""
    ensure_sidecar()
    info = api_get("/settings/storage-path")
    usage = shutil.disk_usage(info["path"])
    result = {
        "path": info["path"], "total_gb": round(usage.total / (1024**3), 2),
        "free_gb": round(usage.free / (1024**3), 2),
        "used_percent": round(usage.used / usage.total * 100, 1),
    }
    output(result, ctx.obj["json"], lambda d: click.echo(
        f"Path: {d['path']}\nTotal: {d['total_gb']} GB\nFree: {d['free_gb']} GB\nUsed: {d['used_percent']}%"
    ))


if __name__ == "__main__":
    cli()

"""FFmpeg audio capture subprocess management for system audio recording."""

import re
import signal
import subprocess
import sys
import threading
from typing import Optional

from loguru import logger

# Module-level store for stderr drain threads (keyed by process id)
_stderr_threads: dict[int, tuple[threading.Thread, list[bytes]]] = {}


def detect_platform() -> str:
    """
    Return a normalized platform identifier for FFmpeg audio source selection.

    Returns:
        "darwin" for macOS, "win32" for Windows, "linux" for Linux/other.
    """
    if sys.platform == "darwin":
        return "darwin"
    elif sys.platform == "win32":
        return "win32"
    else:
        return "linux"


def list_audio_devices() -> list[dict]:
    """List available audio input devices on the current platform.

    Returns list of {"index": int, "name": str}
    """
    platform = detect_platform()
    if platform != "darwin":
        return [{"index": 0, "name": "Default"}]

    try:
        result = subprocess.run(
            ["ffmpeg", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
            capture_output=True, text=True, timeout=10,
        )
        # Parse stderr for audio devices
        lines = result.stderr.split("\n")
        devices = []
        in_audio = False
        for line in lines:
            if "audio devices" in line.lower():
                in_audio = True
                continue
            if in_audio and "[" in line and "]" in line:
                # Parse lines like: [AVFoundation indev @ 0x...] [0] MacBook Air麦克风
                match = re.search(r'\[(\d+)\]\s+(.+)$', line)
                if match:
                    devices.append({
                        "index": int(match.group(1)),
                        "name": match.group(2).strip(),
                    })
        return devices if devices else [{"index": 0, "name": "Default"}]
    except Exception as exc:
        logger.warning("Failed to list audio devices: {}", exc)
        return [{"index": 0, "name": "Default"}]


def start_audio_capture(output_path: str, audio_device_index: int = 0) -> Optional[subprocess.Popen]:
    """
    Launch an FFmpeg subprocess that captures system audio to a WAV file.

    Audio format: 16kHz, mono, pcm_s16le WAV. The -y flag overwrites existing files.

    Platform-specific input devices:
        - macOS (avfoundation): captures from the default audio device (index :0)
        - Windows (dshow): captures from the default audio input

    Args:
        output_path: Absolute path for the output WAV file.
        audio_device_index: Index of the audio input device (macOS avfoundation only).

    Returns:
        Running subprocess.Popen instance, or None if audio capture could not start.
        Call stop_audio_capture() to stop it.
    """
    platform = detect_platform()

    if platform == "darwin":
        ffmpeg_args = [
            "ffmpeg",
            "-y",
            "-loglevel", "error",
            "-f", "avfoundation",
            "-i", f":{audio_device_index}",  # Selected audio device on macOS
            "-ac", "1",            # Mono
            "-ar", "16000",        # 16 kHz sample rate
            "-acodec", "pcm_s16le",
            output_path,
        ]
    elif platform == "win32":
        ffmpeg_args = [
            "ffmpeg",
            "-y",
            "-loglevel", "error",
            "-f", "dshow",
            "-i", "audio=default",
            "-ac", "1",
            "-ar", "16000",
            "-acodec", "pcm_s16le",
            output_path,
        ]
    else:
        # Linux: use pulse or alsa as fallback
        ffmpeg_args = [
            "ffmpeg",
            "-y",
            "-loglevel", "error",
            "-f", "pulse",
            "-i", "default",
            "-ac", "1",
            "-ar", "16000",
            "-acodec", "pcm_s16le",
            output_path,
        ]

    try:
        proc = subprocess.Popen(
            ffmpeg_args,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        # Drain stderr in background to prevent pipe buffer deadlock
        chunks: list[bytes] = []
        def _drain() -> None:
            try:
                assert proc.stderr is not None
                for chunk in iter(lambda: proc.stderr.read(4096), b""):
                    chunks.append(chunk)
            except (OSError, ValueError):
                pass
        t = threading.Thread(target=_drain, daemon=True, name="AudioStderrDrain")
        t.start()
        _stderr_threads[proc.pid] = (t, chunks)
        logger.info("Audio capture started (pid={})", proc.pid)
        return proc
    except FileNotFoundError:
        logger.warning("FFmpeg not found — audio capture disabled")
        return None
    except Exception as exc:
        logger.warning("Failed to start audio capture: {}", exc)
        return None


def stop_audio_capture(proc: Optional[subprocess.Popen]) -> None:
    """
    Cleanly stop an FFmpeg audio capture subprocess.

    Sends SIGTERM (or terminates on Windows) and waits for the process to exit,
    which allows FFmpeg to finalize and flush the WAV file headers properly.

    Args:
        proc: The subprocess.Popen instance returned by start_audio_capture().
    """
    if proc is None:
        return

    already_exited = proc.poll() is not None

    if not already_exited:
        try:
            if sys.platform == "win32":
                proc.terminate()
            else:
                proc.send_signal(signal.SIGTERM)
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        except OSError:
            pass

    # Collect drained stderr
    stderr_output = ""
    entry = _stderr_threads.pop(proc.pid, None)
    if entry:
        t, chunks = entry
        t.join(timeout=5.0)
        stderr_output = b"".join(chunks).decode(errors="replace")

    if proc.returncode not in (0, None, -signal.SIGTERM if sys.platform != "win32" else -1):
        logger.warning(
            "FFmpeg audio capture exited with code {}: {}",
            proc.returncode,
            stderr_output[-500:] if stderr_output else "(no stderr)",
        )
    elif already_exited:
        logger.warning("FFmpeg audio capture had already exited (code={}) before stop was called", proc.returncode)

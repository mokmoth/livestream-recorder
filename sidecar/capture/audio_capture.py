"""FFmpeg audio capture subprocess management for system audio recording."""

import signal
import subprocess
import sys
from typing import Optional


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


def start_audio_capture(output_path: str) -> subprocess.Popen:
    """
    Launch an FFmpeg subprocess that captures system audio to a WAV file.

    Audio format: 16kHz, mono, pcm_s16le WAV. The -y flag overwrites existing files.

    Platform-specific input devices:
        - macOS (avfoundation): captures from the default audio device (index :0)
        - Windows (dshow): captures from the default audio input

    Args:
        output_path: Absolute path for the output WAV file.

    Returns:
        Running subprocess.Popen instance. Call stop_audio_capture() to stop it.
    """
    platform = detect_platform()

    if platform == "darwin":
        ffmpeg_args = [
            "ffmpeg",
            "-y",
            "-f", "avfoundation",
            "-i", ":0",            # Default audio device on macOS
            "-ac", "1",            # Mono
            "-ar", "16000",        # 16 kHz sample rate
            "-acodec", "pcm_s16le",
            output_path,
        ]
    elif platform == "win32":
        ffmpeg_args = [
            "ffmpeg",
            "-y",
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
            "-f", "pulse",
            "-i", "default",
            "-ac", "1",
            "-ar", "16000",
            "-acodec", "pcm_s16le",
            output_path,
        ]

    proc = subprocess.Popen(
        ffmpeg_args,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return proc


def stop_audio_capture(proc: subprocess.Popen) -> None:
    """
    Cleanly stop an FFmpeg audio capture subprocess.

    Sends SIGTERM (or terminates on Windows) and waits for the process to exit,
    which allows FFmpeg to finalize and flush the WAV file headers properly.

    Args:
        proc: The subprocess.Popen instance returned by start_audio_capture().
    """
    if proc.poll() is not None:
        # Process already exited
        return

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

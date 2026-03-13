"""Tests for FFmpeg audio capture subprocess management."""

import os
import sys
import time
import tempfile
import pytest

from capture.audio_capture import detect_platform, start_audio_capture, stop_audio_capture


def test_detect_platform():
    """detect_platform() must return a valid platform string."""
    platform = detect_platform()
    assert platform in ("darwin", "win32", "linux"), (
        f"Unexpected platform string: {platform!r}"
    )
    # On the current test host, it should match sys.platform for darwin/win32
    if sys.platform == "darwin":
        assert platform == "darwin"
    elif sys.platform == "win32":
        assert platform == "win32"


@pytest.mark.skipif(
    sys.platform not in ("darwin", "win32"),
    reason="Audio capture requires macOS or Windows audio device",
)
def test_audio_subprocess_produces_output():
    """FFmpeg audio subprocess must produce a non-empty WAV file after 2 seconds."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        output_path = f.name

    try:
        proc = start_audio_capture(output_path)
        assert proc is not None, "start_audio_capture returned None"
        assert proc.poll() is None, "FFmpeg process exited immediately"

        time.sleep(2.0)  # Record for 2 seconds
        stop_audio_capture(proc)

        assert os.path.exists(output_path), "WAV file was not created"
        file_size = os.path.getsize(output_path)
        assert file_size > 0, "WAV file is empty"
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)

"""Tests for segmented video writer."""
import os, glob, tempfile
import numpy as np
import pytest
from capture.ffmpeg_writer import FFmpegWriter

def test_segment_mode_creates_segments():
    with tempfile.TemporaryDirectory() as tmpdir:
        pattern = os.path.join(tmpdir, "segment_%03d.mp4")
        writer = FFmpegWriter(output_path=pattern, fps=15, width=200, height=200, segment_duration=2)
        frame = np.random.randint(0, 255, (200, 200, 4), dtype=np.uint8)
        for _ in range(75):  # 5 sec * 15 fps
            writer.write_frame(frame)
        writer.close()
        segments = sorted(glob.glob(os.path.join(tmpdir, "segment_*.mp4")))
        assert len(segments) >= 2
        for seg in segments:
            assert os.path.getsize(seg) > 0

def test_single_file_mode_still_works():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "screen.mp4")
        writer = FFmpegWriter(output_path=path, fps=15, width=200, height=200)
        frame = np.random.randint(0, 255, (200, 200, 4), dtype=np.uint8)
        for _ in range(30):
            writer.write_frame(frame)
        writer.close()
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

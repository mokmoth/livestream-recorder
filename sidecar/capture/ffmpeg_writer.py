"""FFmpeg video writer that encodes raw BGRA frames to H.264 MP4."""

import subprocess
import threading

import numpy as np
from loguru import logger


class FFmpegWriter:
    """
    Encodes raw BGRA video frames to H.264 MP4 using an FFmpeg subprocess.

    Frames are piped to FFmpeg's stdin in rawvideo format. The subprocess
    is finalized (and the MP4 container closed) by calling close().

    Usage:
        writer = FFmpegWriter(output_path="/tmp/out.mp4", fps=30, width=800, height=600)
        writer.write_frame(frame)  # frame is a BGRA numpy array
        writer.close()
    """

    def __init__(self, output_path: str, fps: int, width: int, height: int, segment_duration: int = 0) -> None:
        """
        Initialize and launch the FFmpeg encoder subprocess.

        Args:
            output_path: Destination MP4 file path (or segment pattern like segment_%03d.mp4).
            fps: Frames per second for the output video.
            width: Frame width in pixels.
            height: Frame height in pixels.
            segment_duration: If > 0, use FFmpeg segment mode with this duration in seconds.
                              output_path must contain a %03d pattern (e.g. segment_%03d.mp4).
        """
        self._output_path = output_path
        self._fps = fps
        self._width = width
        self._height = height
        self._closed = False
        self._segment_duration = segment_duration

        # libx264 requires even width and height — pad if needed
        pad_w = width + (width % 2)
        pad_h = height + (height % 2)
        needs_pad = pad_w != width or pad_h != height

        # Build output portion of args (single file vs segment mode)
        if segment_duration > 0:
            output_args = [
                "-f", "segment",
                "-segment_time", str(segment_duration),
                "-reset_timestamps", "1",
                output_path,
            ]
        else:
            output_args = [output_path]

        # Force keyframes at segment boundaries when using segment mode so the
        # muxer can split cleanly.  GOP = fps * segment_duration.
        keyframe_args = (
            ["-g", str(fps * segment_duration), "-force_key_frames", f"expr:gte(t,n_forced*{segment_duration})"]
            if segment_duration > 0
            else []
        )

        ffmpeg_args = [
            "ffmpeg",
            "-y",                             # Overwrite output
            "-loglevel", "error",             # Only log errors to stderr
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-s", f"{width}x{height}",        # Frame dimensions (original)
            "-pix_fmt", "bgra",               # Input pixel format (mss output)
            "-r", str(fps),                   # Input frame rate
            "-i", "pipe:0",                   # Read from stdin
            *(["-vf", f"pad={pad_w}:{pad_h}:0:0:black"] if needs_pad else []),
            "-vcodec", "libx264",
            "-pix_fmt", "yuv420p",            # H.264 requires planar YUV
            "-preset", "ultrafast",           # Minimize encoding latency
            "-crf", "23",                     # Reasonable quality
            *keyframe_args,
            *output_args,
        ]

        self._proc = subprocess.Popen(
            ffmpeg_args,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        # Drain stderr in a background thread to prevent pipe buffer deadlock.
        # Without this, FFmpeg blocks when stderr buffer fills (~64KB).
        self._stderr_chunks: list[bytes] = []
        self._stderr_thread = threading.Thread(
            target=self._drain_stderr, daemon=True, name="FFmpegStderrDrain"
        )
        self._stderr_thread.start()

    def _drain_stderr(self) -> None:
        """Read stderr continuously to prevent pipe buffer from filling up."""
        try:
            assert self._proc.stderr is not None
            for chunk in iter(lambda: self._proc.stderr.read(4096), b""):
                self._stderr_chunks.append(chunk)
        except (OSError, ValueError):
            pass

    def write_frame(self, frame: np.ndarray) -> None:
        """
        Write a single raw BGRA frame to the FFmpeg encoder.

        Args:
            frame: BGRA numpy array with shape (height, width, 4).

        Raises:
            RuntimeError: If the writer has already been closed.
            BrokenPipeError: If FFmpeg exited unexpectedly.
        """
        if self._closed:
            raise RuntimeError("FFmpegWriter.write_frame() called after close()")
        if self._proc.stdin is None:
            raise RuntimeError("FFmpeg stdin pipe is unavailable")
        # Check if FFmpeg process is still alive
        if self._proc.poll() is not None:
            stderr = b"".join(self._stderr_chunks).decode(errors="replace")
            raise BrokenPipeError(
                f"FFmpeg exited with code {self._proc.returncode} before write. "
                f"Expected {self._width}x{self._height}, frame shape {frame.shape}. "
                f"Stderr: {stderr[-300:]}"
            )
        self._proc.stdin.write(frame.tobytes())

    def close(self) -> None:
        """
        Finalize the video file.

        Closes FFmpeg's stdin pipe (signals end of stream) and waits for
        FFmpeg to flush and close the MP4 container.
        """
        if self._closed:
            return
        self._closed = True

        if self._proc.stdin is not None:
            try:
                self._proc.stdin.close()
            except OSError:
                pass

        try:
            self._proc.wait(timeout=30.0)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()

        # Wait for stderr drain thread to finish
        self._stderr_thread.join(timeout=5.0)
        stderr_output = b"".join(self._stderr_chunks).decode(errors="replace")

        if self._proc.returncode not in (0, None):
            logger.error(
                "FFmpeg video writer exited with code {}: {}",
                self._proc.returncode,
                stderr_output[-500:] if stderr_output else "(no stderr)",
            )
        else:
            logger.info("FFmpeg video writer closed successfully: {}", self._output_path)

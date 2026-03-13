"""FFmpeg video writer that encodes raw BGRA frames to H.264 MP4."""

import subprocess

import numpy as np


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

    def __init__(self, output_path: str, fps: int, width: int, height: int) -> None:
        """
        Initialize and launch the FFmpeg encoder subprocess.

        Args:
            output_path: Destination MP4 file path.
            fps: Frames per second for the output video.
            width: Frame width in pixels.
            height: Frame height in pixels.
        """
        self._output_path = output_path
        self._fps = fps
        self._width = width
        self._height = height
        self._closed = False

        ffmpeg_args = [
            "ffmpeg",
            "-y",                             # Overwrite output
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-s", f"{width}x{height}",        # Frame dimensions
            "-pix_fmt", "bgra",               # Input pixel format (mss output)
            "-r", str(fps),                   # Input frame rate
            "-i", "pipe:0",                   # Read from stdin
            "-vcodec", "libx264",
            "-pix_fmt", "yuv420p",            # H.264 requires planar YUV
            "-preset", "ultrafast",           # Minimize encoding latency
            "-crf", "23",                     # Reasonable quality
            output_path,
        ]

        self._proc = subprocess.Popen(
            ffmpeg_args,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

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

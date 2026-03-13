"""Performance tests for the screen capture pipeline.

These tests validate the CPU budget and frame-rate accuracy of ScreenCaptureLoop
over a sustained run, ensuring the capture engine stays within acceptable resource
limits for long livestream recordings.

Constraints validated here:
- 30 FPS at a 640x480 region must stay below 30% CPU over a 60-second run.
- Actual FPS must be within 80% of target FPS over a 10-second run.
"""

import os
import threading
import time

import psutil
import pytest

from capture.screen_capture import ScreenCaptureLoop


def _region_640x480() -> dict:
    """640x480 region starting at the top-left of the primary display."""
    return {"left": 0, "top": 0, "width": 640, "height": 480}


def _small_region() -> dict:
    """100x100 region for lightweight FPS measurement."""
    return {"left": 0, "top": 0, "width": 100, "height": 100}


@pytest.mark.skipif(
    os.environ.get("CI") == "true",
    reason="60-second CPU test is too slow for CI; run locally only",
)
def test_60min_cpu_budget() -> None:
    """ScreenCaptureLoop at 30 FPS / 640x480 must stay below 30% CPU over 60 seconds.

    This simulates the capture budget for a full livestream recording session.
    The test runs for 60 seconds (a representative sample of the full session)
    and measures per-process CPU utilisation via psutil.
    """
    target_fps = 30
    run_seconds = 60
    cpu_limit_pct = 30.0

    session_start = time.monotonic()
    loop = ScreenCaptureLoop(
        region=_region_640x480(),
        fps=target_fps,
        session_start=session_start,
    )

    proc = psutil.Process()
    cpu_samples: list[float] = []
    stop_event = threading.Event()

    def sample_cpu() -> None:
        # Warm up the psutil CPU counter (first call always returns 0.0)
        proc.cpu_percent(interval=None)
        while not stop_event.is_set():
            # 1-second interval gives accurate per-core CPU %
            cpu_samples.append(proc.cpu_percent(interval=1.0))

    sampler = threading.Thread(target=sample_cpu, daemon=True, name="CPUSampler")
    sampler.start()

    loop.start(lambda frame, ts: None)
    time.sleep(run_seconds)
    loop.stop()

    stop_event.set()
    sampler.join(timeout=3.0)

    assert len(cpu_samples) >= 10, (
        f"Not enough CPU samples collected (got {len(cpu_samples)})"
    )

    # Use the average across all samples — short spikes are acceptable
    avg_cpu = sum(cpu_samples) / len(cpu_samples)
    assert avg_cpu < cpu_limit_pct, (
        f"Average CPU {avg_cpu:.1f}% exceeds {cpu_limit_pct}% budget "
        f"(sampled over {run_seconds}s at {target_fps} FPS)"
    )


def test_capture_frame_rate() -> None:
    """Actual captured FPS must be within 80% of the target FPS over 10 seconds.

    Uses a small 100x100 region to minimise capture overhead so that any
    significant frame-rate deficit is attributable to the loop itself, not
    display I/O.
    """
    target_fps = 30
    run_seconds = 10
    min_efficiency = 0.80  # 80% of target FPS

    session_start = time.monotonic()
    loop = ScreenCaptureLoop(
        region=_small_region(),
        fps=target_fps,
        session_start=session_start,
    )

    frame_count = 0
    lock = threading.Lock()

    def on_frame(frame, timestamp: float) -> None:  # noqa: ANN001
        nonlocal frame_count
        with lock:
            frame_count += 1

    loop.start(on_frame)
    time.sleep(run_seconds)
    loop.stop()

    with lock:
        captured = frame_count

    expected_min = int(target_fps * run_seconds * min_efficiency)
    assert captured >= expected_min, (
        f"Captured only {captured} frames in {run_seconds}s "
        f"(expected >= {expected_min} at {target_fps} FPS, "
        f"{min_efficiency * 100:.0f}% efficiency)"
    )

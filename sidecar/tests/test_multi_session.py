"""Tests for multi-session support: concurrent sessions, slot isolation, serial post-processing."""

import threading
import time
from unittest.mock import MagicMock, patch

import pytest

from models.session import SessionConfig, SessionState


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def session_manager():
    """Create a fresh SessionManager with all capture dependencies mocked."""
    with (
        patch("capture.session_manager.ScreenCaptureLoop") as mock_loop_cls,
        patch("capture.session_manager.start_audio_capture") as mock_audio_start,
        patch("capture.session_manager.stop_audio_capture"),
        patch("capture.session_manager.FFmpegWriter") as mock_writer_cls,
        patch("capture.session_manager.get_session_dir") as mock_get_dir,
        patch("capture.session_manager.ScreenshotManager"),
        patch("capture.session_manager.DanmakuManager"),
        patch("capture.session_manager.transcribe_audio"),
        patch("capture.session_manager.generate_summary"),
        patch("capture.session_manager.get_config") as mock_cfg,
    ):
        mock_loop = MagicMock()
        mock_loop_cls.return_value = mock_loop

        mock_audio_proc = MagicMock()
        mock_audio_proc.poll.return_value = None
        mock_audio_start.return_value = mock_audio_proc

        mock_writer = MagicMock()
        mock_writer_cls.return_value = mock_writer

        from pathlib import Path
        mock_get_dir.return_value = Path("/tmp/test_multi_sessions/test")

        cfg = MagicMock()
        cfg.llm_api_key = ""
        mock_cfg.return_value = cfg

        from capture.session_manager import SessionManager
        mgr = SessionManager()
        yield mgr


def _make_config(slot_id: str = "slot-1") -> SessionConfig:
    return SessionConfig(
        region={"left": 0, "top": 0, "width": 800, "height": 600},
        fps=30,
        alias="test",
        slot_id=slot_id,
    )


# ---------------------------------------------------------------------------
# Test 1: start_session can be called 3 times with different slot_ids
# ---------------------------------------------------------------------------

def test_start_three_concurrent_sessions(session_manager):
    """start_session can be called 3 times with different slot_ids, all return state=recording."""
    statuses = []
    for i in range(1, 4):
        status = session_manager.start_session(_make_config(f"slot-{i}"))
        statuses.append(status)

    assert len(statuses) == 3
    for s in statuses:
        assert s.state == SessionState.recording
        assert s.slot_id in ("slot-1", "slot-2", "slot-3")


# ---------------------------------------------------------------------------
# Test 2: start_session raises RuntimeError if same slot_id already active
# ---------------------------------------------------------------------------

def test_duplicate_slot_id_raises(session_manager):
    """start_session raises RuntimeError if same slot_id already has an active recording."""
    session_manager.start_session(_make_config("slot-1"))

    with pytest.raises(RuntimeError, match="slot-1"):
        session_manager.start_session(_make_config("slot-1"))


# ---------------------------------------------------------------------------
# Test 3: start_session raises RuntimeError if 4th slot attempted
# ---------------------------------------------------------------------------

def test_max_concurrent_sessions(session_manager):
    """start_session raises RuntimeError if 4th slot_id is attempted (max 3)."""
    for i in range(1, 4):
        session_manager.start_session(_make_config(f"slot-{i}"))

    with pytest.raises(RuntimeError, match="[Mm]ax"):
        session_manager.start_session(_make_config("slot-4"))


# ---------------------------------------------------------------------------
# Test 4: stop_session on one does not affect others
# ---------------------------------------------------------------------------

def test_stop_one_does_not_affect_others(session_manager):
    """stop_session on one session does not affect other active sessions."""
    s1 = session_manager.start_session(_make_config("slot-1"))
    s2 = session_manager.start_session(_make_config("slot-2"))

    session_manager.stop_session(s1.session_id)

    # slot-2 should still be recording
    status2 = session_manager.get_status(s2.session_id)
    assert status2.state == SessionState.recording

    # slot-1 should be idle
    status1 = session_manager.get_status(s1.session_id)
    assert status1.state == SessionState.idle


# ---------------------------------------------------------------------------
# Test 5: PostProcessingQueue processes jobs serially
# ---------------------------------------------------------------------------

def test_post_processing_queue_serial():
    """PostProcessingQueue processes jobs serially (job 2 starts only after job 1 completes)."""
    from capture.post_processing_queue import PostProcessingQueue

    execution_log = []  # records (job_id, event) tuples
    lock = threading.Lock()

    def slow_callback(session_id, audio_path, session_dir):
        with lock:
            execution_log.append((session_id, "start"))
        time.sleep(0.1)
        with lock:
            execution_log.append((session_id, "end"))

    queue = PostProcessingQueue()
    queue.enqueue("job-1", "/tmp/a.wav", "/tmp/dir1", slow_callback)
    queue.enqueue("job-2", "/tmp/b.wav", "/tmp/dir2", slow_callback)

    # Wait for both to complete
    time.sleep(0.5)
    queue.stop()

    with lock:
        log = list(execution_log)

    # job-1 must start and end before job-2 starts
    assert log == [
        ("job-1", "start"),
        ("job-1", "end"),
        ("job-2", "start"),
        ("job-2", "end"),
    ]


# ---------------------------------------------------------------------------
# Test 6: get_active_sessions returns all recording sessions
# ---------------------------------------------------------------------------

def test_get_active_sessions(session_manager):
    """get_active_sessions returns list of all currently recording sessions."""
    session_manager.start_session(_make_config("slot-1"))
    session_manager.start_session(_make_config("slot-2"))

    active = session_manager.get_active_sessions()
    assert len(active) == 2
    slot_ids = {s.slot_id for s in active}
    assert slot_ids == {"slot-1", "slot-2"}


# ---------------------------------------------------------------------------
# Test 7: stop_all_sessions stops all and enqueues post-processing
# ---------------------------------------------------------------------------

def test_stop_all_sessions(session_manager):
    """stop_all_sessions stops all recording sessions and enqueues all for post-processing."""
    session_manager.start_session(_make_config("slot-1"))
    session_manager.start_session(_make_config("slot-2"))
    session_manager.start_session(_make_config("slot-3"))

    results = session_manager.stop_all_sessions()
    assert len(results) == 3
    for s in results:
        assert s.state == SessionState.idle

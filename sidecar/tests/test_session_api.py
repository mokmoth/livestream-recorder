"""Integration tests for session REST API endpoints.

All actual capture operations (mss, FFmpeg) are mocked so tests validate the
state machine and API contract without touching OS-level resources.
"""

import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import patch, MagicMock


# ---------------------------------------------------------------------------
# App fixture with mocked capture
# ---------------------------------------------------------------------------

@pytest.fixture
async def client():
    """
    Async HTTP client connected to the FastAPI app.

    Mocks ScreenCaptureLoop and FFmpeg operations so no real screen/audio
    capture happens during tests.
    """
    from main import app

    with (
        patch("capture.session_manager.ScreenCaptureLoop") as mock_loop_cls,
        patch("capture.session_manager.start_audio_capture") as mock_audio_start,
        patch("capture.session_manager.stop_audio_capture") as mock_audio_stop,
        patch("capture.session_manager.FFmpegWriter") as mock_writer_cls,
        patch("capture.session_manager.get_session_dir") as mock_get_dir,
    ):
        # Configure mocks
        mock_loop = MagicMock()
        mock_loop_cls.return_value = mock_loop

        mock_audio_proc = MagicMock()
        mock_audio_proc.poll.return_value = None
        mock_audio_start.return_value = mock_audio_proc

        mock_writer = MagicMock()
        mock_writer_cls.return_value = mock_writer

        from pathlib import Path
        mock_get_dir.return_value = Path("/tmp/test_sessions/2026-03-13_00-00")

        # Reset session manager state between tests
        from capture.session_manager import _session_manager
        _session_manager._sessions.clear()

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac


# ---------------------------------------------------------------------------
# Default request body
# ---------------------------------------------------------------------------

START_BODY = {
    "region": {"left": 0, "top": 0, "width": 800, "height": 600},
    "fps": 30,
    "alias": "test",
}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_start_session(client: AsyncClient):
    """POST /session/start returns 200 with state=recording and a session_id."""
    response = await client.post("/session/start", json=START_BODY)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["state"] == "recording"
    assert "session_id" in data
    assert data["session_id"] != ""


@pytest.mark.asyncio
async def test_stop_session(client: AsyncClient):
    """POST /session/{id}/stop returns 200 with state=idle."""
    # First start a session
    start_resp = await client.post("/session/start", json=START_BODY)
    assert start_resp.status_code == 200
    session_id = start_resp.json()["session_id"]

    # Then stop it
    stop_resp = await client.post(f"/session/{session_id}/stop")
    assert stop_resp.status_code == 200, stop_resp.text
    data = stop_resp.json()
    assert data["state"] == "idle"
    assert data["session_id"] == session_id


@pytest.mark.asyncio
async def test_status_states(client: AsyncClient):
    """GET /session/{id}/status returns a valid SessionState value."""
    from models.session import SessionState

    # Start a session
    start_resp = await client.post("/session/start", json=START_BODY)
    assert start_resp.status_code == 200
    session_id = start_resp.json()["session_id"]

    # Check status while recording
    status_resp = await client.get(f"/session/{session_id}/status")
    assert status_resp.status_code == 200, status_resp.text
    data = status_resp.json()
    assert data["state"] in [s.value for s in SessionState]
    assert data["session_id"] == session_id


@pytest.mark.asyncio
async def test_start_duplicate_returns_409(client: AsyncClient):
    """Starting a second session while one is recording returns 409 Conflict."""
    # Start first session
    first = await client.post("/session/start", json=START_BODY)
    assert first.status_code == 200

    # Attempt to start a second session
    second = await client.post("/session/start", json=START_BODY)
    assert second.status_code == 409, f"Expected 409, got {second.status_code}: {second.text}"


@pytest.mark.asyncio
async def test_stop_nonexistent_returns_404(client: AsyncClient):
    """Stopping a session with an unknown ID returns 404."""
    response = await client.post("/session/unknown-session-id/stop")
    assert response.status_code == 404, f"Expected 404, got {response.status_code}: {response.text}"

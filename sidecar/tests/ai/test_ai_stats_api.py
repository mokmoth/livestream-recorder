"""Integration tests for GET /session/{id}/ai-stats endpoint."""

import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import patch, MagicMock

from models.session import SessionState, SessionStatus


# ---------------------------------------------------------------------------
# App fixture
# ---------------------------------------------------------------------------

@pytest.fixture
async def client():
    """Async HTTP client connected to the FastAPI app with mocked session manager."""
    from main import app

    with (
        patch("capture.session_manager.ScreenCaptureLoop"),
        patch("capture.session_manager.start_audio_capture"),
        patch("capture.session_manager.stop_audio_capture"),
        patch("capture.session_manager.FFmpegWriter"),
        patch("capture.session_manager.get_session_dir"),
    ):
        from capture.session_manager import _session_manager
        _session_manager._sessions.clear()

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac


def _mock_status(
    session_id: str = "test-session-123",
    stt_status: str = "none",
    screenshot_count: int = 0,
    danmaku_count: int = 0,
) -> SessionStatus:
    return SessionStatus(
        session_id=session_id,
        state=SessionState.recording,
        stt_status=stt_status,
        screenshot_count=screenshot_count,
        danmaku_count=danmaku_count,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestGetAiStats:
    async def test_returns_200_with_correct_fields(self, client: AsyncClient):
        """GET /session/{id}/ai-stats returns 200 with AiStats JSON."""
        session_id = "test-session-123"
        mock_status = _mock_status(
            session_id=session_id,
            stt_status="pending",
            screenshot_count=5,
            danmaku_count=12,
        )

        with patch("api.ai_stats._session_manager") as mock_mgr:
            mock_mgr.get_status.return_value = mock_status
            response = await client.get(f"/session/{session_id}/ai-stats")

        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == session_id
        assert data["stt_status"] == "pending"
        assert data["screenshot_count"] == 5
        assert data["danmaku_count"] == 12
        assert "transcript_segments" in data

    async def test_returns_404_for_unknown_session(self, client: AsyncClient):
        """GET /session/{id}/ai-stats returns 404 for unknown session_id."""
        with patch("api.ai_stats._session_manager") as mock_mgr:
            mock_mgr.get_status.side_effect = KeyError("session not found")
            response = await client.get("/session/nonexistent-session/ai-stats")

        assert response.status_code == 404

    async def test_default_values_when_no_ai_activity(self, client: AsyncClient):
        """GET /session/{id}/ai-stats returns 0 counts when no AI activity yet."""
        session_id = "fresh-session"
        mock_status = _mock_status(
            session_id=session_id,
            stt_status="none",
            screenshot_count=0,
            danmaku_count=0,
        )

        with patch("api.ai_stats._session_manager") as mock_mgr:
            mock_mgr.get_status.return_value = mock_status
            response = await client.get(f"/session/{session_id}/ai-stats")

        assert response.status_code == 200
        data = response.json()
        assert data["stt_status"] == "none"
        assert data["screenshot_count"] == 0
        assert data["danmaku_count"] == 0

    async def test_stt_status_complete_after_transcription(self, client: AsyncClient):
        """GET /session/{id}/ai-stats returns stt_status='complete' after STT finishes."""
        session_id = "done-session"
        mock_status = _mock_status(
            session_id=session_id,
            stt_status="complete",
            screenshot_count=3,
            danmaku_count=47,
        )

        with patch("api.ai_stats._session_manager") as mock_mgr:
            mock_mgr.get_status.return_value = mock_status
            response = await client.get(f"/session/{session_id}/ai-stats")

        assert response.status_code == 200
        data = response.json()
        assert data["stt_status"] == "complete"
        assert data["screenshot_count"] == 3
        assert data["danmaku_count"] == 47

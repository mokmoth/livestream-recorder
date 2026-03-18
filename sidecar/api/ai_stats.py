"""FastAPI router for AI processing stats endpoint."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from capture.session_manager import _session_manager


router = APIRouter(prefix="/session", tags=["ai"])


class AiStats(BaseModel):
    """Real-time AI processing statistics for a recording session."""

    session_id: str
    stt_status: str  # none|pending|processing|complete|error
    transcript_segments: int = 0
    screenshot_count: int = 0
    danmaku_count: int = 0


@router.get("/{session_id}/ai-stats", response_model=AiStats)
async def get_ai_stats(session_id: str) -> AiStats:
    """
    Get real-time AI processing statistics for a session.

    Returns stt_status, screenshot_count, and danmaku_count from the
    session manager's in-memory counters.

    Returns 404 if the session_id is not found.
    """
    try:
        status = _session_manager.get_status(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return AiStats(
        session_id=status.session_id,
        stt_status=status.stt_status,
        transcript_segments=0,  # future: count segments from transcript.jsonl
        screenshot_count=status.screenshot_count,
        danmaku_count=status.danmaku_count,
    )

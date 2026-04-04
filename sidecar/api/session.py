"""FastAPI router for session lifecycle endpoints (start, stop, status)."""

import os

from fastapi import APIRouter, HTTPException
from loguru import logger

from analysis.storage import ExtractionDB
from capture.session_manager import _session_manager
from models.session import SessionConfig, SessionStatus

router = APIRouter(prefix="/session", tags=["session"])


class _StartRequest(SessionConfig):
    """Request body for POST /session/start (extends SessionConfig)."""


@router.post("/start", response_model=SessionStatus)
async def start_session(request: _StartRequest) -> SessionStatus:
    """
    Start a new recording session.

    Returns 409 Conflict if a session is already recording.
    """
    try:
        status = _session_manager.start_session(request)
    except RuntimeError as exc:
        logger.warning("Cannot start session: {}", exc)
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Failed to start session: {}", exc)
        raise HTTPException(status_code=500, detail=f"Failed to start session: {exc}") from exc

    logger.info("Session {} started (state={})", status.session_id, status.state)
    return status


@router.post("/{session_id}/stop", response_model=SessionStatus)
async def stop_session(session_id: str) -> SessionStatus:
    """
    Stop a recording session.

    Returns 404 if the session_id is not found.
    """
    try:
        status = _session_manager.stop_session(session_id)
    except KeyError as exc:
        logger.warning("Stop: session not found: {}", session_id)
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Failed to stop session {}: {}", session_id, exc)
        raise HTTPException(status_code=500, detail=f"Failed to stop session: {exc}") from exc

    logger.info("Session {} stopped (state={})", status.session_id, status.state)
    return status


@router.get("/{session_id}/status", response_model=SessionStatus)
async def get_session_status(session_id: str) -> SessionStatus:
    """
    Get the current status of a recording session.

    Returns 404 if the session_id is not found.
    """
    try:
        status = _session_manager.get_status(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return status


@router.get("/{session_id}/extractions")
async def get_extractions(
    session_id: str,
    type: str = "all",
    from_time: float = 0.0,
    to_time: float = 999999.0,
) -> dict:
    """Query extraction results for a session."""
    try:
        record = _session_manager._get_record(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    db_path = os.path.join(record.session_dir, "session.db")
    if not os.path.exists(db_path):
        return {"transcripts": [], "keyframes": [], "danmaku": [], "status": []}

    db = ExtractionDB(db_path)
    try:
        result = {}
        if type in ("all", "transcripts"):
            result["transcripts"] = db.query_transcripts(from_time, to_time)
        if type in ("all", "keyframes"):
            result["keyframes"] = db.query_keyframes(from_time, to_time)
        if type in ("all", "danmaku"):
            result["danmaku"] = db.query_danmaku(from_time, to_time)
        result["status"] = db.get_all_statuses()
        return result
    finally:
        db.close()

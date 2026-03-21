"""FastAPI router for session lifecycle endpoints (start, stop, status, multi-session)."""

from fastapi import APIRouter, HTTPException
from loguru import logger

from capture.session_manager import _session_manager
from models.session import SessionConfig, SessionStatus

router = APIRouter(prefix="/session", tags=["session"])


class _StartRequest(SessionConfig):
    """Request body for POST /session/start (extends SessionConfig).

    Inherits slot_id from SessionConfig (default "slot-1").
    """


@router.post("/start", response_model=SessionStatus)
async def start_session(request: _StartRequest) -> SessionStatus:
    """
    Start a new recording session.

    Accepts optional slot_id (default "slot-1") for multi-session support.
    Returns 409 Conflict if slot is already active or max concurrent reached.
    """
    try:
        status = _session_manager.start_session(request)
    except RuntimeError as exc:
        logger.warning("Cannot start session: {}", exc)
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Failed to start session: {}", exc)
        raise HTTPException(status_code=500, detail=f"Failed to start session: {exc}") from exc

    logger.info(
        "Session {} started (slot={}, state={})",
        status.session_id, status.slot_id, status.state,
    )
    return status


@router.post("/stop-all", response_model=list[SessionStatus])
async def stop_all_sessions() -> list[SessionStatus]:
    """
    Stop all currently recording sessions.

    Returns a list of SessionStatus for each stopped session (empty list if none active).
    """
    try:
        statuses = _session_manager.stop_all_sessions()
    except Exception as exc:
        logger.error("Failed to stop all sessions: {}", exc)
        raise HTTPException(status_code=500, detail=f"Failed to stop all sessions: {exc}") from exc

    logger.info("Stopped {} sessions", len(statuses))
    return statuses


@router.get("/active", response_model=list[SessionStatus])
async def get_active_sessions() -> list[SessionStatus]:
    """
    List all currently recording sessions.

    Returns a list of SessionStatus for each active session (empty list if none).
    """
    return _session_manager.get_active_sessions()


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


@router.post("/{session_id}/undo-stop", response_model=SessionStatus)
async def undo_auto_stop(session_id: str) -> SessionStatus:
    """
    Undo an auto-stop within the 10-second undo window.

    Returns 404 if session not found, 409 if undo window expired or session not auto-stopped.
    """
    try:
        status = _session_manager.undo_auto_stop(session_id)
    except KeyError as exc:
        logger.warning("Undo: session not found: {}", session_id)
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        logger.warning("Undo failed for session {}: {}", session_id, exc)
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Undo failed for session {}: {}", session_id, exc)
        raise HTTPException(status_code=500, detail=f"Undo failed: {exc}") from exc

    logger.info("Session {} undo auto-stop (state={})", status.session_id, status.state)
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

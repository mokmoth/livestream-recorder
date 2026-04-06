"""FastAPI router for session lifecycle endpoints (start, stop, status)."""

import os
from typing import Optional

from fastapi import APIRouter, HTTPException
from loguru import logger
from pydantic import BaseModel as PydanticBaseModel

from analysis.storage import ExtractionDB
from capture.session_manager import _session_manager
from models.session import SessionConfig, SessionState, SessionStatus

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


class AnalyzeRequest(PydanticBaseModel):
    content_type: str = "auto"
    custom_prompt: str = ""
    prompt_template: Optional[str] = None


@router.post("/{session_id}/analyze")
async def analyze_session(session_id: str, request: AnalyzeRequest) -> dict:
    try:
        record = _session_manager._get_record(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    db_path = os.path.join(record.session_dir, "session.db")
    if not os.path.exists(db_path):
        raise HTTPException(status_code=400, detail="No extraction data found")

    from analysis.content_analyzer import ContentAnalyzer
    from analysis.cloud_api import CloudAPIClient

    db = ExtractionDB(db_path)
    cloud = CloudAPIClient(base_url=record.config.api_base_url, api_key=record.config.api_key, model=record.config.api_model)
    cloud.probe_availability()
    if not cloud.available:
        db.close(); cloud.close()
        raise HTTPException(status_code=503, detail="AI API not available")

    import threading
    def run():
        try:
            ContentAnalyzer(db=db, session_dir=record.session_dir, cloud_client=cloud,
                content_type=request.content_type, custom_prompt=request.custom_prompt,
                prompt_template=request.prompt_template).analyze()
        finally:
            cloud.close()
    threading.Thread(target=run, daemon=True, name="ManualAnalysis").start()
    return {"status": "started"}


@router.get("/{session_id}/analysis")
async def get_analysis(session_id: str) -> dict:
    try:
        record = _session_manager._get_record(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    db_path = os.path.join(record.session_dir, "session.db")
    if not os.path.exists(db_path):
        return {"meta": None, "segments": [], "report_path": None}

    db = ExtractionDB(db_path)
    try:
        meta = db.get_analysis_meta()
        segments = db.query_analysis_segments(0.0, 999999.0)
        report_path = os.path.join(record.session_dir, "analysis_report.md")
        return {"meta": meta, "segments": segments,
                "report_path": report_path if os.path.exists(report_path) else None}
    finally:
        db.close()


@router.get("/current")
async def get_current_session() -> dict:
    """Get current recording status without needing session_id."""
    for sid, record in _session_manager._sessions.items():
        if record.state == SessionState.recording:
            status = _session_manager.get_status(sid)
            return {
                "recording": True,
                "session_id": sid,
                "state": status.state.value,
                "duration_seconds": status.duration_seconds,
                "file_size_bytes": status.file_size_bytes,
                "cpu_percent": status.cpu_percent,
            }
    return {"recording": False}

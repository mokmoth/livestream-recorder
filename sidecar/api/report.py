"""FastAPI router for session report endpoint."""

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from loguru import logger

from models.report import ReportResponse
from storage.file_store import build_timeline, get_default_base_dir

router = APIRouter(prefix="/session", tags=["report"])


@router.get("/{dir_name}/report", response_model=ReportResponse)
async def get_session_report(dir_name: str) -> ReportResponse:
    """
    Return the full merged timeline report for a session.

    Resolves session_dir = base_dir / dir_name, calls build_timeline(),
    and loads summary.json if present.

    Returns 404 if the session directory does not exist.
    Returns 400 if dir_name contains path traversal characters.
    """
    base_dir = Path(get_default_base_dir())
    target = (base_dir / dir_name).resolve()

    # Path traversal guard
    try:
        target.relative_to(base_dir.resolve())
    except ValueError:
        logger.warning("GET /session/{}/report: path traversal attempt blocked", dir_name)
        raise HTTPException(status_code=400, detail="Invalid session directory name")

    if not target.exists() or not target.is_dir():
        logger.warning("GET /session/{}/report: not found", dir_name)
        raise HTTPException(status_code=404, detail=f"Session '{dir_name}' not found")

    events = build_timeline(str(target))

    summary: dict | None = None
    summary_path = target / "summary.json"
    if summary_path.exists():
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Could not read summary.json for {}: {}", dir_name, exc)

    logger.debug("GET /session/{}/report → {} events", dir_name, len(events))
    return ReportResponse(
        session_dir=str(target),
        events=events,
        summary=summary,
    )

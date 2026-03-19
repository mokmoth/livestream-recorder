"""FastAPI router for session history endpoints (list, delete)."""

import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException
from loguru import logger

from models.report import SessionSummaryInfo
from storage.file_store import get_default_base_dir, list_sessions

router = APIRouter(prefix="/sessions", tags=["history"])


@router.get("", response_model=list[SessionSummaryInfo])
async def get_sessions() -> list[SessionSummaryInfo]:
    """
    Return a list of all past recording sessions, sorted newest first.

    Scans the default sessions base directory for valid session directories.
    """
    base_dir = get_default_base_dir()
    sessions = list_sessions(base_dir)
    logger.debug("GET /sessions → {} sessions found", len(sessions))
    return sessions


@router.delete("/{dir_name}", status_code=204)
async def delete_session(dir_name: str) -> None:
    """
    Permanently delete a session directory.

    Returns 404 if the session directory does not exist.
    Returns 400 if dir_name contains path traversal characters.

    The parent directory (base_dir) is verified before deletion to prevent
    path traversal attacks.
    """
    base_dir = Path(get_default_base_dir())
    target = (base_dir / dir_name).resolve()

    # Path traversal guard: resolved path must be a direct child of base_dir
    try:
        target.relative_to(base_dir.resolve())
    except ValueError:
        logger.warning("DELETE /sessions/{}: path traversal attempt blocked", dir_name)
        raise HTTPException(status_code=400, detail="Invalid session directory name")

    if not target.exists() or not target.is_dir():
        logger.warning("DELETE /sessions/{}: not found", dir_name)
        raise HTTPException(status_code=404, detail=f"Session '{dir_name}' not found")

    try:
        shutil.rmtree(target)
        logger.info("DELETE /sessions/{}: removed successfully", dir_name)
    except OSError as exc:
        logger.error("Failed to delete session {}: {}", dir_name, exc)
        raise HTTPException(
            status_code=500, detail=f"Failed to delete session: {exc}"
        ) from exc

"""FastAPI router for session history endpoints (list, search, delete)."""

import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from loguru import logger

from models.report import SearchResult, SessionSummaryInfo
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


@router.get("/search", response_model=list[SearchResult])
async def search_sessions(
    q: str = Query(..., min_length=1, description="Search keyword"),
    date_from: str | None = Query(None, description="Start date filter (YYYY-MM-DD)"),
    date_to: str | None = Query(None, description="End date filter (YYYY-MM-DD)"),
) -> list[SearchResult]:
    """
    Full-text search across all session transcripts and danmaku.

    Uses SQLite FTS5 with unicode61 tokenizer for Chinese character support.
    """
    from main import search_index as _search_index

    results = _search_index.search(q, date_from=date_from, date_to=date_to)
    logger.debug("GET /sessions/search?q={} → {} results", q, len(results))
    return [SearchResult(**r) for r in results]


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

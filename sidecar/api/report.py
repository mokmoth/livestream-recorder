"""FastAPI router for session report and export endpoints."""

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from loguru import logger
from pydantic import BaseModel

from export.markdown_exporter import export_markdown
from export.pdf_exporter import export_pdf
from models.report import ReportResponse
from storage.file_store import build_timeline, get_default_base_dir

router = APIRouter(prefix="/session", tags=["report"])


class ExportPdfRequest(BaseModel):
    """Request body for PDF export."""

    output_path: str
    sections: list[str]


class ExportMarkdownRequest(BaseModel):
    """Request body for Markdown export."""

    output_dir: str
    sections: list[str]


class ExportResponse(BaseModel):
    """Response for export endpoints."""

    status: str
    path: str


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


def _resolve_session_dir(dir_name: str) -> Path:
    """Resolve and validate a session directory name.

    Returns the resolved Path. Raises HTTPException on traversal or missing dir.
    """
    base_dir = Path(get_default_base_dir())
    target = (base_dir / dir_name).resolve()

    try:
        target.relative_to(base_dir.resolve())
    except ValueError:
        logger.warning("Export /session/{}: path traversal attempt blocked", dir_name)
        raise HTTPException(status_code=400, detail="Invalid session directory name")

    if not target.exists() or not target.is_dir():
        logger.warning("Export /session/{}: not found", dir_name)
        raise HTTPException(status_code=404, detail=f"Session '{dir_name}' not found")

    return target


@router.post("/{dir_name}/export/pdf", response_model=ExportResponse)
async def export_session_pdf(dir_name: str, body: ExportPdfRequest) -> ExportResponse:
    """Export a session report as PDF.

    Validates that dir_name resolves to a child of base_dir (path traversal guard).
    Returns 404 if session dir not found, 500 on export failure.
    """
    target = _resolve_session_dir(dir_name)

    try:
        export_pdf(str(target), body.output_path, body.sections)
    except FileNotFoundError as exc:
        logger.error("PDF export failed for {}: {}", dir_name, exc)
        raise HTTPException(status_code=500, detail=str(exc))
    except Exception as exc:
        logger.error("PDF export failed for {}: {}", dir_name, exc)
        raise HTTPException(status_code=500, detail=f"Export failed: {exc}")

    logger.info("POST /session/{}/export/pdf → {}", dir_name, body.output_path)
    return ExportResponse(status="ok", path=body.output_path)


@router.post("/{dir_name}/export/markdown", response_model=ExportResponse)
async def export_session_markdown(dir_name: str, body: ExportMarkdownRequest) -> ExportResponse:
    """Export a session report as Markdown with images folder.

    Validates that dir_name resolves to a child of base_dir (path traversal guard).
    Returns 404 if session dir not found, 500 on export failure.
    """
    target = _resolve_session_dir(dir_name)

    try:
        export_markdown(str(target), body.output_dir, body.sections)
    except Exception as exc:
        logger.error("Markdown export failed for {}: {}", dir_name, exc)
        raise HTTPException(status_code=500, detail=f"Export failed: {exc}")

    logger.info("POST /session/{}/export/markdown → {}", dir_name, body.output_dir)
    return ExportResponse(status="ok", path=body.output_dir)

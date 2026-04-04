"""FastAPI router for listing completed recordings."""

from fastapi import APIRouter

from models.session import RecordingEntry
from storage.file_store import list_recordings

router = APIRouter(tags=["recordings"])


@router.get("/recordings", response_model=list[RecordingEntry])
async def get_recordings() -> list[RecordingEntry]:
    """Return all completed recordings sorted by newest first."""
    return list_recordings()

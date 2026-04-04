"""FastAPI router for listing completed recordings."""

import os
import threading

from fastapi import APIRouter, HTTPException

from models.session import RecordingEntry
from storage.file_store import list_recordings

router = APIRouter(tags=["recordings"])


@router.get("/recordings", response_model=list[RecordingEntry])
async def get_recordings() -> list[RecordingEntry]:
    """Return all completed recordings sorted by newest first."""
    return list_recordings()


@router.post("/recordings/analyze")
async def analyze_recording(request: dict) -> dict:
    """Trigger analysis for a recording by dir_path."""
    from analysis.content_analyzer import ContentAnalyzer
    from analysis.cloud_api import CloudAPIClient
    from analysis.storage import ExtractionDB

    dir_path = request.get("dir_path", "")
    db_path = os.path.join(dir_path, "session.db")
    if not os.path.exists(db_path):
        raise HTTPException(status_code=400, detail="No extraction data found")

    api_base_url = request.get("api_base_url", "")
    api_key = request.get("api_key", "")
    api_model = request.get("api_model", "")

    db = ExtractionDB(db_path)
    cloud = CloudAPIClient(base_url=api_base_url, api_key=api_key, model=api_model)
    cloud.probe_availability()
    if not cloud.available:
        db.close()
        cloud.close()
        raise HTTPException(status_code=503, detail="AI API not available")

    content_type = request.get("content_type", "auto")
    custom_prompt = request.get("custom_prompt", "")

    def run() -> None:
        try:
            ContentAnalyzer(
                db=db,
                session_dir=dir_path,
                cloud_client=cloud,
                content_type=content_type,
                custom_prompt=custom_prompt,
            ).analyze()
        finally:
            cloud.close()

    threading.Thread(target=run, daemon=True, name="ManualAnalysis").start()
    return {"status": "started"}

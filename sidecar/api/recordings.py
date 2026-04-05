"""FastAPI router for listing completed recordings."""

import os
import threading

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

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


@router.get("/recordings/{dir_name}/detail")
async def get_recording_detail(dir_name: str) -> dict:
    """Return all extraction and analysis data for a recording."""
    from storage.file_store import get_default_base_dir
    from analysis.storage import ExtractionDB
    from pathlib import Path

    base_dir = Path(get_default_base_dir())
    session_dir = base_dir / dir_name
    if not session_dir.exists():
        raise HTTPException(status_code=404, detail=f"Recording '{dir_name}' not found")

    video_path = session_dir / "screen.mp4"
    audio_path = session_dir / "audio.wav"
    db_path = session_dir / "session.db"

    result = {
        "dir_name": dir_name,
        "dir_path": str(session_dir),
        "video_path": str(video_path) if video_path.exists() else None,
        "audio_path": str(audio_path) if audio_path.exists() else None,
        "transcripts": [],
        "keyframes": [],
        "danmaku": [],
        "analysis_meta": None,
        "analysis_segments": [],
    }

    if db_path.exists():
        db = ExtractionDB(str(db_path))
        try:
            result["transcripts"] = db.query_transcripts(0.0, 999999.0)
            result["keyframes"] = db.query_keyframes(0.0, 999999.0)
            result["danmaku"] = db.query_danmaku(0.0, 999999.0)
            result["analysis_meta"] = db.get_analysis_meta()
            result["analysis_segments"] = db.query_analysis_segments(0.0, 999999.0)
        finally:
            db.close()

    return result


@router.get("/recordings/{dir_name}/keyframes/{filename}")
async def get_keyframe_image(dir_name: str, filename: str) -> FileResponse:
    """Serve a keyframe image file."""
    from storage.file_store import get_default_base_dir
    from pathlib import Path

    base_dir = Path(get_default_base_dir())
    image_path = base_dir / dir_name / "keyframes" / filename

    if not image_path.exists() or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Keyframe not found")

    return FileResponse(str(image_path), media_type="image/png")


@router.get("/recordings/{dir_name}/video")
async def get_video_file(dir_name: str) -> FileResponse:
    """Serve the session video file."""
    from storage.file_store import get_default_base_dir
    from pathlib import Path

    base_dir = Path(get_default_base_dir())
    video_path = base_dir / dir_name / "screen.mp4"

    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video not found")

    return FileResponse(str(video_path), media_type="video/mp4")


@router.get("/recordings/{dir_name}/audio")
async def get_audio_file(dir_name: str) -> FileResponse:
    """Serve the session audio file."""
    from storage.file_store import get_default_base_dir
    from pathlib import Path

    base_dir = Path(get_default_base_dir())
    audio_path = base_dir / dir_name / "audio.wav"

    if not audio_path.exists():
        raise HTTPException(status_code=404, detail="Audio not found")

    return FileResponse(str(audio_path), media_type="audio/wav")

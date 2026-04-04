"""FastAPI router for device enumeration."""

from fastapi import APIRouter

from capture.audio_capture import list_audio_devices

router = APIRouter(tags=["devices"])


@router.get("/devices/audio")
async def get_audio_devices() -> list[dict]:
    """List available audio input devices."""
    return list_audio_devices()

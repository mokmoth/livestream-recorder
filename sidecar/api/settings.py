"""FastAPI router for application settings."""
import os
import shutil
from fastapi import APIRouter, HTTPException
from storage.settings import get_storage_path, set_storage_path

router = APIRouter(prefix="/settings", tags=["settings"])

@router.get("/storage-path")
async def get_path() -> dict:
    path = get_storage_path()
    try:
        usage = shutil.disk_usage(path)
        free_gb = usage.free / (1024**3)
    except Exception:
        free_gb = -1
    return {"path": path, "free_gb": round(free_gb, 2)}

@router.post("/storage-path")
async def set_path(request: dict) -> dict:
    path = request.get("path", "")
    # Empty path = reset to default
    if not path:
        set_storage_path("")
        default_path = get_storage_path()
        return {"path": default_path, "status": "ok"}
    if not os.path.isdir(path):
        raise HTTPException(status_code=400, detail="Directory does not exist")
    test_file = os.path.join(path, ".write_test")
    try:
        with open(test_file, "w") as f:
            f.write("test")
        os.unlink(test_file)
    except Exception:
        raise HTTPException(status_code=400, detail="Directory is not writable")
    set_storage_path(path)
    return {"path": path, "status": "ok"}

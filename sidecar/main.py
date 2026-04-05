"""FastAPI sidecar entry point for LiveStream Recorder."""

import sys
import threading
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from api.devices import router as devices_router
from api.health import router as health_router
from api.recordings import router as recordings_router
from api.session import router as session_router
from api.settings import router as settings_router


def _stdin_shutdown_listener() -> None:
    """
    Read stdin in a background thread.
    Exit the process when "q" is received or stdin closes (EOF).
    This allows the Tauri host to signal graceful shutdown.
    """
    try:
        for line in sys.stdin:
            if line.strip() == "q":
                logger.info("Received shutdown signal via stdin, exiting...")
                sys.exit(0)
    except (EOFError, OSError):
        pass
    logger.info("Stdin closed, exiting...")
    sys.exit(0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the stdin listener thread then yield for request handling."""
    listener = threading.Thread(target=_stdin_shutdown_listener, daemon=True)
    listener.start()
    logger.info("Sidecar started, listening on 127.0.0.1:8008")
    yield
    logger.info("Sidecar shutting down")


app = FastAPI(title="LiveStream Recorder Sidecar", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "tauri://localhost",
        "https://tauri.localhost",
        "http://localhost:1420",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(devices_router)
app.include_router(health_router)
app.include_router(recordings_router)
app.include_router(session_router)
app.include_router(settings_router)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8008)

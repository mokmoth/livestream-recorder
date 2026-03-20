"""FastAPI sidecar entry point for LiveStream Recorder."""

import sys
import threading
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from api.ai_stats import router as ai_stats_router
from api.health import router as health_router
from api.report import router as report_router
from api.session import router as session_router
from api.sessions import router as sessions_router
from search.search_index import SearchIndex
from storage.file_store import get_default_base_dir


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


# Module-level search index instance, accessible by sessions.py via import
search_index = SearchIndex(get_default_base_dir())


def _build_search_index() -> None:
    """Build the FTS5 search index in a background thread at startup."""
    try:
        search_index.build()
        logger.info("Search index build complete")
    except Exception as exc:
        logger.warning("Search index build failed (non-fatal): {}", exc)


def _warmup_ocr() -> None:
    """Pre-load PaddleOCR model in a background thread during sidecar startup.

    This avoids 2-4 second startup latency on first session start.
    Runs in a daemon thread so it does not block the lifespan handler.
    """
    try:
        from ai.danmaku.ocr_scanner import warmup
        warmup()
        logger.info("PaddleOCR warmup complete")
    except Exception as exc:
        logger.warning("PaddleOCR warmup failed (non-fatal): {}", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the stdin listener and OCR warmup threads, then yield for request handling."""
    listener = threading.Thread(target=_stdin_shutdown_listener, daemon=True)
    listener.start()

    warmup_thread = threading.Thread(target=_warmup_ocr, daemon=True, name="ocr-warmup")
    warmup_thread.start()

    index_thread = threading.Thread(target=_build_search_index, daemon=True, name="search-index")
    index_thread.start()

    logger.info("Sidecar started, listening on 127.0.0.1:8008")
    yield
    logger.info("Sidecar shutting down")


app = FastAPI(title="LiveStream Recorder Sidecar", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["tauri://localhost", "https://tauri.localhost"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(session_router)
app.include_router(ai_stats_router)
app.include_router(sessions_router)
app.include_router(report_router)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8008)

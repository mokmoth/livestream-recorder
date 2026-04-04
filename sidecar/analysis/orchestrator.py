"""Pipeline orchestrator: manages extraction pipeline lifecycle and degradation."""

import os
import threading
import time
from typing import Optional

import numpy as np
from loguru import logger

from analysis.audio_transcriber import AudioTranscriber
from analysis.cloud_api import CloudAPIClient
from analysis.danmaku_extractor import DanmakuExtractor
from analysis.frame_extractor import FrameExtractor
from analysis.storage import ExtractionDB


class PipelineOrchestrator:
    def __init__(self) -> None:
        self._db: Optional[ExtractionDB] = None
        self._cloud: Optional[CloudAPIClient] = None
        self._frame_extractor: Optional[FrameExtractor] = None
        self._danmaku_extractor: Optional[DanmakuExtractor] = None
        self._audio_transcriber: Optional[AudioTranscriber] = None
        self._audio_thread: Optional[threading.Thread] = None
        self._analysis_thread: Optional[threading.Thread] = None
        self._analysis_config: dict = {}
        self._session_dir: str = ""
        self._enabled = False
        self._running = False
        self._frame_interval = 2.0
        self._last_frame_time = 0.0
        self._pending_frame: Optional[tuple[np.ndarray, float]] = None
        self._frame_lock = threading.Lock()
        self._frame_event = threading.Event()

    @property
    def db(self) -> Optional[ExtractionDB]:
        return self._db

    def start(self, session_dir: str, audio_path: str, config: dict, session_start: float) -> None:
        if not config.get("enable_analysis", False):
            self._enabled = False
            return

        self._enabled = True
        self._session_dir = session_dir
        self._analysis_config = {
            "content_type": config.get("content_type", "auto"),
            "custom_prompt": config.get("custom_prompt", ""),
            "auto_analyze": config.get("auto_analyze", True),
            "prompt_template": config.get("prompt_template"),
        }
        db_path = os.path.join(session_dir, "session.db")
        self._db = ExtractionDB(db_path)

        base_url = config.get("api_base_url", "")
        api_key = config.get("api_key", "")
        model = config.get("api_model", "")
        self._cloud = CloudAPIClient(base_url=base_url, api_key=api_key, model=model)
        if base_url and api_key:
            self._cloud.probe_availability()
            if self._cloud.available:
                logger.info("Cloud API available (model={})", model)
            else:
                logger.warning("Cloud API not available, using local/pending")

        keyframes_dir = os.path.join(session_dir, "keyframes")
        os.makedirs(keyframes_dir, exist_ok=True)
        self._frame_extractor = FrameExtractor(
            db=self._db, keyframes_dir=keyframes_dir, cloud_client=self._cloud,
        )
        self._db.set_status("video", "running")

        danmaku_region = config.get("danmaku_region")
        self._danmaku_extractor = DanmakuExtractor(
            db=self._db, cloud_client=self._cloud, danmaku_region=danmaku_region,
        )
        if danmaku_region:
            self._db.set_status("danmaku", "running")

        asr_config = {
            "mode": config.get("asr_mode", "auto"),
            "whisper_model": config.get("whisper_model", "base"),
            "app_key": config.get("asr_app_key", ""),
            "access_key": config.get("asr_access_key", ""),
            "resource_id": config.get("asr_resource_id", "volc.bigasr.sauc.duration"),
        }

        self._audio_transcriber = AudioTranscriber(
            audio_path=audio_path, db=self._db, cloud_client=self._cloud,
            segment_duration=30.0, session_start=session_start,
            asr_config=asr_config,
        )

        # Start background analysis thread — processes frames without blocking capture
        self._running = True
        self._analysis_thread = threading.Thread(
            target=self._analysis_loop, daemon=True, name="AnalysisLoop",
        )
        self._analysis_thread.start()

        logger.info("Extraction pipelines started (cloud={}, danmaku={})",
                     self._cloud.available, danmaku_region is not None)

    def on_frame(self, frame: np.ndarray, timestamp: float) -> None:
        """
        Called from the capture thread. Must be non-blocking.
        Copies the frame and signals the analysis thread to process it.
        """
        if not self._enabled:
            return
        if timestamp - self._last_frame_time < self._frame_interval:
            return
        self._last_frame_time = timestamp

        # Store a copy of the frame for the analysis thread (non-blocking)
        with self._frame_lock:
            self._pending_frame = (frame.copy(), timestamp)
        self._frame_event.set()

    def _analysis_loop(self) -> None:
        """Background thread that processes frames from the capture loop."""
        while self._running:
            # Wait for a new frame (with timeout to check _running flag)
            if not self._frame_event.wait(timeout=1.0):
                continue
            self._frame_event.clear()

            # Get the pending frame
            with self._frame_lock:
                pending = self._pending_frame
                self._pending_frame = None
            if pending is None:
                continue

            frame, timestamp = pending

            if self._frame_extractor is not None:
                try:
                    self._frame_extractor.process_frame(frame, timestamp)
                except Exception as exc:
                    logger.error("Frame extractor error: {}", exc)
                    if self._db:
                        self._db.set_status("video", "error", error_msg=str(exc))

            if self._danmaku_extractor is not None:
                try:
                    self._danmaku_extractor.process_frame(frame, timestamp)
                except Exception as exc:
                    logger.error("Danmaku extractor error: {}", exc)
                    if self._db:
                        self._db.set_status("danmaku", "error", error_msg=str(exc))

    def stop(self) -> None:
        if not self._enabled:
            return

        # Stop the analysis loop thread (non-blocking — give it 2s max)
        self._running = False
        self._frame_event.set()  # Wake it up so it can exit
        if self._analysis_thread is not None:
            self._analysis_thread.join(timeout=2.0)

        if self._db:
            video_status = self._db.get_status("video")
            if video_status and video_status["status"] == "running":
                self._db.set_status("video", "done", progress=1.0)
            danmaku_status = self._db.get_status("danmaku")
            if danmaku_status and danmaku_status["status"] == "running":
                self._db.set_status("danmaku", "done", progress=1.0)

        if self._audio_transcriber is not None:
            self._audio_thread = threading.Thread(
                target=self._run_audio_processing, daemon=True, name="AudioTranscriberPost",
            )
            self._audio_thread.start()
            # Do NOT join — audio processing runs in background.
            # Status is tracked via extraction_status table.

        logger.info("Extraction pipelines stopped (audio processing in background)")

    def _run_audio_processing(self) -> None:
        try:
            if self._audio_transcriber:
                self._audio_transcriber.process_file()
        except Exception as exc:
            logger.error("Post-recording audio processing failed: {}", exc)
            if self._db:
                self._db.set_status("audio", "error", error_msg=str(exc))

        # Auto-trigger content analysis after ASR
        if self._analysis_config.get("auto_analyze") and self._db and self._cloud:
            try:
                from analysis.content_analyzer import ContentAnalyzer
                logger.info("Auto-triggering content analysis...")
                analyzer = ContentAnalyzer(
                    db=self._db, session_dir=self._session_dir, cloud_client=self._cloud,
                    content_type=self._analysis_config.get("content_type", "auto"),
                    custom_prompt=self._analysis_config.get("custom_prompt", ""),
                    prompt_template=self._analysis_config.get("prompt_template"),
                )
                analyzer.analyze()
            except Exception as exc:
                logger.error("Auto content analysis failed: {}", exc)

        if self._cloud:
            self._cloud.close()
        logger.info("Audio background processing finished")

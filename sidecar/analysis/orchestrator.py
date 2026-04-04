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
        self._enabled = False
        self._frame_interval = 2.0
        self._last_frame_time = 0.0

    @property
    def db(self) -> Optional[ExtractionDB]:
        return self._db

    def start(self, session_dir: str, audio_path: str, config: dict, session_start: float) -> None:
        if not config.get("enable_analysis", False):
            self._enabled = False
            return

        self._enabled = True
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

        self._audio_transcriber = AudioTranscriber(
            audio_path=audio_path, db=self._db, cloud_client=self._cloud,
            segment_duration=30.0, session_start=session_start,
        )

        logger.info("Extraction pipelines started (cloud={}, danmaku={})",
                     self._cloud.available, danmaku_region is not None)

    def on_frame(self, frame: np.ndarray, timestamp: float) -> None:
        if not self._enabled:
            return
        if timestamp - self._last_frame_time < self._frame_interval:
            return
        self._last_frame_time = timestamp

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
            self._audio_thread.join()

        if self._cloud:
            self._cloud.close()

        logger.info("Extraction pipelines stopped")

    def _run_audio_processing(self) -> None:
        try:
            if self._audio_transcriber:
                self._audio_transcriber.process_file()
        except Exception as exc:
            logger.error("Post-recording audio processing failed: {}", exc)
            if self._db:
                self._db.set_status("audio", "error", error_msg=str(exc))

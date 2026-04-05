"""Audio transcription pipeline: segments audio and runs ASR."""

import io
import wave
from typing import Optional

from loguru import logger

from analysis.cloud_api import CloudAPIClient
from analysis.storage import ExtractionDB


class AudioTranscriber:
    """
    Transcribes audio files with three modes:
    - "cloud": Volcano Engine ASR only
    - "local": Local faster-whisper only
    - "auto": Try cloud first, fall back to local, then pending
    """

    def __init__(self, audio_path: str, db: ExtractionDB, cloud_client: CloudAPIClient,
                 segment_duration: float = 30.0, session_start: float = 0.0,
                 asr_config: Optional[dict] = None) -> None:
        self._audio_path = audio_path
        self._db = db
        self._cloud = cloud_client
        self._segment_duration = segment_duration
        self._session_start = session_start
        self._asr_config = asr_config or {}
        self._asr_mode = self._asr_config.get("mode", "auto")
        self._whisper_model = self._asr_config.get("whisper_model", "base")

    def process_file(self) -> None:
        self._db.set_status("audio", "running")
        try:
            # Try whole-file transcription first (better quality)
            if self._try_whole_file():
                self._db.set_status("audio", "done", progress=1.0)
                return

            # Fallback: segment-by-segment processing
            segments = self._read_segments()
            total = len(segments)

            if total == 0:
                self._db.set_status("audio", "done", progress=1.0)
                return

            # Cloud ASR: parallel (3 threads). Local Whisper: serial (CPU-bound, shared model).
            use_parallel = self._asr_mode in ("cloud", "auto") and self._asr_config.get("app_key")

            completed = [0]

            def process_segment(start_time: float, end_time: float, audio_bytes: bytes) -> None:
                text, confidence, source = self._transcribe_segment(audio_bytes)
                self._db.insert_transcript(start_time, end_time, text, confidence, source)
                completed[0] += 1
                self._db.set_status("audio", "running", progress=completed[0] / total)

            if use_parallel:
                from concurrent.futures import ThreadPoolExecutor, as_completed
                logger.info("Processing {} audio segments in parallel (cloud ASR)", total)
                with ThreadPoolExecutor(max_workers=3) as pool:
                    futures = [
                        pool.submit(process_segment, start_time, end_time, audio_bytes)
                        for start_time, end_time, audio_bytes in segments
                    ]
                    for future in as_completed(futures):
                        try:
                            future.result()
                        except Exception as exc:
                            logger.warning("Audio segment transcription failed: {}", exc)
            else:
                logger.info("Processing {} audio segments serially (local Whisper)", total)
                for start_time, end_time, audio_bytes in segments:
                    try:
                        process_segment(start_time, end_time, audio_bytes)
                    except Exception as exc:
                        logger.warning("Audio segment transcription failed: {}", exc)

            self._db.set_status("audio", "done", progress=1.0)
        except Exception as exc:
            logger.error("Audio transcriber failed: {}", exc)
            self._db.set_status("audio", "error", error_msg=str(exc))

    def _try_whole_file(self) -> bool:
        """Try whole-file transcription. Returns True on success."""
        mode = self._asr_mode

        # Cloud ASR (Volcano Engine WebSocket)
        if mode in ("cloud", "auto"):
            if self._try_cloud_asr():
                return True
            if mode == "cloud":
                return False  # Don't fall back if explicitly cloud-only

        # Local Whisper
        if mode in ("local", "auto"):
            if self._try_local_whisper():
                return True

        return False

    def _try_cloud_asr(self) -> bool:
        """Try Volcano Engine ASR on the whole file."""
        app_key = self._asr_config.get("app_key", "")
        access_key = self._asr_config.get("access_key", "")
        if not app_key or not access_key:
            return False
        try:
            from analysis.asr_client import transcribe_wav
            results = transcribe_wav(
                wav_path=self._audio_path,
                app_key=app_key,
                access_key=access_key,
                resource_id=self._asr_config.get("resource_id", "volc.bigasr.sauc.duration"),
            )
            if results:
                for r in results:
                    self._db.insert_transcript(
                        r["start_time"], r["end_time"], r["text"], 0.95, "cloud",
                    )
                logger.info("Cloud ASR: {} segments transcribed", len(results))
                return True
        except Exception as exc:
            logger.warning("Cloud ASR failed: {}", exc)
        return False

    def _try_local_whisper(self) -> bool:
        """Try local faster-whisper on the whole file."""
        try:
            from analysis.local_whisper import is_available, transcribe_file
            if not is_available():
                logger.warning("Local whisper not available (faster-whisper not installed)")
                return False
            results = transcribe_file(self._audio_path, model_size=self._whisper_model)
            if results:
                for r in results:
                    self._db.insert_transcript(
                        r["start_time"], r["end_time"], r["text"], 0.85, "local",
                    )
                logger.info("Local whisper: {} segments transcribed", len(results))
                return True
        except Exception as exc:
            logger.warning("Local whisper failed: {}", exc)
        return False

    def _read_segments(self) -> list[tuple[float, float, bytes]]:
        segments = []
        with wave.open(self._audio_path, "rb") as wf:
            sample_rate = wf.getframerate()
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            total_frames = wf.getnframes()
            frames_per_segment = int(sample_rate * self._segment_duration)
            offset = 0
            while offset < total_frames:
                chunk_frames = min(frames_per_segment, total_frames - offset)
                raw = wf.readframes(chunk_frames)
                start_time = offset / sample_rate
                end_time = (offset + chunk_frames) / sample_rate
                buf = io.BytesIO()
                with wave.open(buf, "wb") as seg_wf:
                    seg_wf.setnchannels(n_channels)
                    seg_wf.setsampwidth(sampwidth)
                    seg_wf.setframerate(sample_rate)
                    seg_wf.writeframes(raw)
                segments.append((start_time, end_time, buf.getvalue()))
                offset += chunk_frames
        return segments

    def _transcribe_segment(self, audio_bytes: bytes) -> tuple[str, float, str]:
        """Transcribe a single segment with mode-based fallback."""
        mode = self._asr_mode

        if mode in ("cloud", "auto"):
            result = self._segment_cloud(audio_bytes)
            if result:
                return result
            if mode == "cloud":
                return "", 0.0, "pending"

        if mode in ("local", "auto"):
            result = self._segment_local(audio_bytes)
            if result:
                return result

        return "", 0.0, "pending"

    def _segment_cloud(self, audio_bytes: bytes) -> Optional[tuple[str, float, str]]:
        app_key = self._asr_config.get("app_key", "")
        access_key = self._asr_config.get("access_key", "")
        if not app_key or not access_key:
            return None
        try:
            import os
            import tempfile
            from analysis.asr_client import transcribe_wav
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                f.write(audio_bytes)
                tmp_path = f.name
            try:
                results = transcribe_wav(
                    wav_path=tmp_path, app_key=app_key, access_key=access_key,
                    resource_id=self._asr_config.get("resource_id", "volc.bigasr.sauc.duration"),
                )
                if results:
                    text = " ".join(r["text"] for r in results)
                    return text, 0.95, "cloud"
            finally:
                os.unlink(tmp_path)
        except Exception as exc:
            logger.warning("Cloud ASR segment failed: {}", exc)
        return None

    def _segment_local(self, audio_bytes: bytes) -> Optional[tuple[str, float, str]]:
        try:
            from analysis.local_whisper import is_available, transcribe_bytes
            if not is_available():
                return None
            result = transcribe_bytes(audio_bytes, model_size=self._whisper_model)
            if result["text"]:
                return result["text"], result["confidence"], "local"
        except Exception as exc:
            logger.warning("Local whisper segment failed: {}", exc)
        return None

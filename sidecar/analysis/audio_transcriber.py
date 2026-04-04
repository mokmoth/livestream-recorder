"""Audio transcription pipeline: segments audio and runs ASR."""

import io
import tempfile
import wave
from typing import Optional

from loguru import logger

from analysis.cloud_api import CloudAPIClient
from analysis.storage import ExtractionDB


def _has_local_whisper() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def _transcribe_local(audio_bytes: bytes) -> dict:
    from faster_whisper import WhisperModel
    import os
    model = WhisperModel("base", device="cpu", compute_type="int8")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(audio_bytes)
        tmp_path = f.name
    try:
        segments, info = model.transcribe(tmp_path, language="zh")
        text = " ".join(seg.text for seg in segments)
        return {"text": text.strip(), "confidence": 0.8}
    finally:
        os.unlink(tmp_path)


class AudioTranscriber:
    def __init__(self, audio_path: str, db: ExtractionDB, cloud_client: CloudAPIClient,
                 segment_duration: float = 30.0, session_start: float = 0.0,
                 asr_config: Optional[dict] = None) -> None:
        self._audio_path = audio_path
        self._db = db
        self._cloud = cloud_client
        self._segment_duration = segment_duration
        self._session_start = session_start
        self._asr_config = asr_config

    def process_file(self) -> None:
        self._db.set_status("audio", "running")
        try:
            # If ASR config is available, try sending the whole file first
            if self._asr_config and self._asr_config.get("app_key") and self._asr_config.get("access_key"):
                if self._try_whole_file_asr():
                    self._db.set_status("audio", "done", progress=1.0)
                    return

            # Fallback: segment-by-segment processing
            segments = self._read_segments()
            total = len(segments)
            for i, (start_time, end_time, audio_bytes) in enumerate(segments):
                text, confidence, source = self._transcribe_segment(audio_bytes)
                self._db.insert_transcript(start_time, end_time, text, confidence, source)
                self._db.set_status("audio", "running", progress=(i + 1) / total)
            self._db.set_status("audio", "done", progress=1.0)
        except Exception as exc:
            logger.error("Audio transcriber failed: {}", exc)
            self._db.set_status("audio", "error", error_msg=str(exc))

    def _try_whole_file_asr(self) -> bool:
        """Try to transcribe the entire audio file via ASR client. Returns True on success."""
        try:
            from analysis.asr_client import transcribe_wav

            results = transcribe_wav(
                wav_path=self._audio_path,
                app_key=self._asr_config["app_key"],
                access_key=self._asr_config["access_key"],
                resource_id=self._asr_config.get("resource_id", "volc.bigasr.sauc.duration"),
            )
            if results:
                for r in results:
                    self._db.insert_transcript(
                        r["start_time"], r["end_time"], r["text"], 0.95, "asr",
                    )
                return True
        except Exception as exc:
            logger.warning("Whole-file ASR failed, falling back to segments: {}", exc)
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
        # Try ASR client first if configured
        if self._asr_config and self._asr_config.get("app_key") and self._asr_config.get("access_key"):
            try:
                from analysis.asr_client import transcribe_wav
                import os

                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                    f.write(audio_bytes)
                    tmp_path = f.name
                try:
                    results = transcribe_wav(
                        wav_path=tmp_path,
                        app_key=self._asr_config["app_key"],
                        access_key=self._asr_config["access_key"],
                        resource_id=self._asr_config.get("resource_id", "volc.bigasr.sauc.duration"),
                    )
                    if results:
                        text = " ".join(r["text"] for r in results)
                        return text, 0.95, "asr"
                finally:
                    os.unlink(tmp_path)
            except Exception as exc:
                logger.warning("ASR segment transcription failed: {}", exc)

        # Fallback: cloud client (chat API)
        if self._cloud.available:
            try:
                result = self._cloud.transcribe_audio(audio_bytes)
                return result["text"], result.get("confidence", 0.9), "cloud"
            except Exception as exc:
                logger.warning("Cloud ASR failed, trying local: {}", exc)

        # Fallback: local whisper
        if _has_local_whisper():
            try:
                result = _transcribe_local(audio_bytes)
                return result["text"], result.get("confidence", 0.8), "local"
            except Exception as exc:
                logger.warning("Local whisper failed: {}", exc)

        return "", 0.0, "pending"

"""Audio transcription pipeline: segments audio and runs ASR."""

import io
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
    import tempfile, os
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
                 segment_duration: float = 30.0, session_start: float = 0.0) -> None:
        self._audio_path = audio_path
        self._db = db
        self._cloud = cloud_client
        self._segment_duration = segment_duration
        self._session_start = session_start

    def process_file(self) -> None:
        self._db.set_status("audio", "running")
        try:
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
        if self._cloud.available:
            try:
                result = self._cloud.transcribe_audio(audio_bytes)
                return result["text"], result.get("confidence", 0.9), "cloud"
            except Exception as exc:
                logger.warning("Cloud ASR failed, trying local: {}", exc)
        if _has_local_whisper():
            try:
                result = _transcribe_local(audio_bytes)
                return result["text"], result.get("confidence", 0.8), "local"
            except Exception as exc:
                logger.warning("Local whisper failed: {}", exc)
        return "", 0.0, "pending"

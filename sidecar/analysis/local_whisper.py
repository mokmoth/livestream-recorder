"""Local speech-to-text using faster-whisper."""

import os
import tempfile
from typing import Optional

from loguru import logger

_model = None
_model_size = None


def is_available() -> bool:
    """Check if faster-whisper is installed."""
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def _get_model(model_size: str = "base"):
    """Get or create the cached whisper model."""
    global _model, _model_size
    if _model is not None and _model_size == model_size:
        return _model

    from faster_whisper import WhisperModel
    logger.info("Loading Whisper model '{}' (first load may download ~150MB)...", model_size)
    _model = WhisperModel(model_size, device="cpu", compute_type="int8")
    _model_size = model_size
    logger.info("Whisper model '{}' loaded", model_size)
    return _model


def transcribe_file(wav_path: str, model_size: str = "base") -> list[dict]:
    """
    Transcribe a WAV file using local faster-whisper.

    Args:
        wav_path: Path to the WAV audio file.
        model_size: Whisper model size ("tiny", "base", "small", "medium", "large-v3").

    Returns:
        List of {"text": str, "start_time": float, "end_time": float}
    """
    try:
        model = _get_model(model_size)
        segments, info = model.transcribe(wav_path, language="zh", beam_size=5)

        results = []
        for seg in segments:
            text = seg.text.strip()
            if text:
                results.append({
                    "text": text,
                    "start_time": seg.start,
                    "end_time": seg.end,
                })

        logger.info("Local whisper transcribed {} segments from {}", len(results), wav_path)
        return results
    except Exception as exc:
        logger.error("Local whisper transcription failed: {}", exc)
        return []


def transcribe_bytes(audio_bytes: bytes, model_size: str = "base") -> dict:
    """
    Transcribe audio bytes (WAV format).

    Returns: {"text": str, "confidence": float}
    """
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(audio_bytes)
            tmp_path = f.name
        try:
            results = transcribe_file(tmp_path, model_size)
            text = " ".join(r["text"] for r in results)
            return {"text": text.strip(), "confidence": 0.85}
        finally:
            os.unlink(tmp_path)
    except Exception as exc:
        logger.error("Local whisper bytes transcription failed: {}", exc)
        return {"text": "", "confidence": 0.0}

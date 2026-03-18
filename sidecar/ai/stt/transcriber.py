"""STT transcriber — mlx-whisper wrapper with Belle Chinese model."""

import json
import logging
import platform
import sys
from pathlib import Path

from ai.stt.audio_preprocessor import preprocess_audio
from ai.stt.text_normalizer import normalize_chinese
from models.ai_events import TranscriptSegment

logger = logging.getLogger(__name__)

# Platform guard: mlx-whisper only works on Apple Silicon (macOS arm64)
if sys.platform != "darwin" or platform.machine() != "arm64":
    raise RuntimeError(
        "mlx-whisper requires macOS on Apple Silicon (arm64). "
        f"Current platform: {sys.platform}/{platform.machine()}"
    )

try:
    import mlx_whisper
except ImportError as exc:
    raise RuntimeError(
        "mlx-whisper is not installed. Install with: uv pip install mlx-whisper"
    ) from exc

# Primary model: Belle fine-tuned on Chinese (24-65% relative WER improvement)
# Fallback: mlx-community quantized large-v3-turbo if Belle is unavailable
_PRIMARY_MODEL = "BELLE-2/Belle-whisper-large-v3-turbo-zh"
_FALLBACK_MODEL = "mlx-community/whisper-large-v3-turbo"

_CLEANED_FILENAME = "audio_cleaned.wav"
_TRANSCRIPT_FILENAME = "transcript.jsonl"


def transcribe_audio(wav_path: str, output_dir: str) -> list[TranscriptSegment]:
    """Transcribe a WAV file using mlx-whisper with the Belle Chinese model.

    Pipeline:
      1. Preprocess audio (denoise + resample to 16kHz mono) → audio_cleaned.wav
      2. Run mlx-whisper transcription with VAD filtering
      3. Normalize each segment text via normalize_chinese (Traditional → Simplified)
      4. Filter empty segments
      5. Write segments to output_dir/transcript.jsonl (one JSON object per line)
      6. Return list of TranscriptSegment

    Args:
        wav_path: Path to the raw recorded WAV file.
        output_dir: Directory to write audio_cleaned.wav and transcript.jsonl.

    Returns:
        List of TranscriptSegment with sentence-level time boundaries.

    Raises:
        RuntimeError: If transcription fails on both primary and fallback model.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    cleaned_path = str(output_path / _CLEANED_FILENAME)

    # Step 1: preprocess (denoise + resample)
    preprocess_audio(wav_path, cleaned_path)

    # Step 2: transcribe with VAD
    result = _run_transcription(cleaned_path)

    # Step 3-4: normalize text, filter empty
    segments: list[TranscriptSegment] = []
    for seg in result.get("segments", []):
        raw_text = seg.get("text", "").strip()
        if not raw_text:
            continue
        normalized = normalize_chinese(raw_text)
        if not normalized.strip():
            continue
        segments.append(
            TranscriptSegment(
                start=float(seg["start"]),
                end=float(seg["end"]),
                text=normalized,
            )
        )

    # Step 5: write JSONL
    jsonl_path = output_path / _TRANSCRIPT_FILENAME
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for seg in segments:
            fh.write(
                json.dumps(
                    {"start": seg.start, "end": seg.end, "text": seg.text},
                    ensure_ascii=False,
                )
            )
            fh.write("\n")

    logger.info(
        "Transcription complete: %d segments written to %s",
        len(segments),
        jsonl_path,
    )

    return segments


def _run_transcription(cleaned_path: str) -> dict:
    """Run mlx_whisper.transcribe with Belle model, falling back to community model."""
    transcribe_kwargs = {
        "language": "zh",
        "word_timestamps": False,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 500},
        "condition_on_previous_text": False,
    }

    try:
        logger.info("Transcribing with primary model: %s", _PRIMARY_MODEL)
        return mlx_whisper.transcribe(
            cleaned_path,
            path_or_hf_repo=_PRIMARY_MODEL,
            **transcribe_kwargs,
        )
    except Exception as primary_exc:
        logger.warning(
            "Primary model failed (%s), falling back to %s: %s",
            _PRIMARY_MODEL,
            _FALLBACK_MODEL,
            primary_exc,
        )

    try:
        return mlx_whisper.transcribe(
            cleaned_path,
            path_or_hf_repo=_FALLBACK_MODEL,
            **transcribe_kwargs,
        )
    except Exception as fallback_exc:
        raise RuntimeError(
            f"Transcription failed on both models. "
            f"Fallback error: {fallback_exc!r}"
        ) from fallback_exc

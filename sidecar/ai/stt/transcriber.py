"""STT transcriber — mlx-whisper wrapper with Belle Chinese model."""

from models.ai_events import TranscriptSegment


def transcribe_audio(wav_path: str) -> list[TranscriptSegment]:
    """Transcribe a WAV file using mlx-whisper with the Belle Chinese model.

    Args:
        wav_path: Path to the preprocessed 16kHz mono WAV file.

    Returns:
        List of TranscriptSegment with sentence-level time boundaries.

    Raises:
        NotImplementedError: Stub — implemented in Phase 2 Plan 02.
    """
    raise NotImplementedError("transcribe_audio implemented in Plan 02")

"""Audio preprocessing — denoise and resample WAV to 16kHz mono for Whisper."""


def preprocess_audio(input_path: str, output_path: str) -> None:
    """Denoise and resample audio to 16kHz mono for STT input.

    Pipeline: stereo-to-mono → resample to 16kHz → spectral-gating denoise.

    Args:
        input_path: Path to the raw recorded WAV file.
        output_path: Path to write the cleaned 16kHz mono WAV.

    Raises:
        NotImplementedError: Stub — implemented in Phase 2 Plan 02.
    """
    raise NotImplementedError("preprocess_audio implemented in Plan 02")

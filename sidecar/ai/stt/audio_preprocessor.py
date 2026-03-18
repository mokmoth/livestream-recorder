"""Audio preprocessing — denoise and resample WAV to 16kHz mono for Whisper."""

import numpy as np
import noisereduce as nr
import scipy.signal
import soundfile as sf

_TARGET_RATE = 16000


def preprocess_audio(input_path: str, output_path: str) -> None:
    """Denoise and resample WAV to 16kHz mono for STT input.

    Pipeline:
      1. Read WAV (any sample rate, any channel count)
      2. Convert to mono by averaging channels
      3. Resample to 16kHz if needed
      4. Apply non-stationary spectral-gating denoising (handles background music)
      5. Write cleaned audio to output_path

    Args:
        input_path: Path to the raw recorded WAV file.
        output_path: Path to write the cleaned 16kHz mono WAV.
    """
    data, rate = sf.read(input_path, always_2d=True)

    # Step 1: stereo (or multi-channel) to mono
    mono = data.mean(axis=1).astype(np.float32)

    # Step 2: resample to 16kHz if needed
    if rate != _TARGET_RATE:
        num_samples = int(len(mono) * _TARGET_RATE / rate)
        mono = scipy.signal.resample(mono, num_samples).astype(np.float32)
        rate = _TARGET_RATE

    # Step 3: non-stationary spectral-gating denoise
    # stationary=False handles background music whose frequency profile changes over time.
    # prop_decrease=0.75 reduces noise by 75% while preserving speech presence.
    cleaned = nr.reduce_noise(
        y=mono,
        sr=rate,
        stationary=False,
        prop_decrease=0.75,
    )

    sf.write(output_path, cleaned.astype(np.float32), rate)

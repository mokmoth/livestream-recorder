"""Tests for audio_preprocessor — denoise and resample pipeline."""

import numpy as np
import pytest
import soundfile as sf

from ai.stt.audio_preprocessor import preprocess_audio


def _make_sine_wav(path: str, rate: int, channels: int, duration_sec: float = 0.5) -> None:
    """Write a sine wave WAV file to *path* for testing."""
    t = np.linspace(0, duration_sec, int(rate * duration_sec), endpoint=False)
    sine = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    if channels == 1:
        sf.write(str(path), sine, rate, subtype="PCM_16")
    else:
        stereo = np.column_stack([sine, sine * 0.8])
        sf.write(str(path), stereo, rate, subtype="PCM_16")


def _make_noisy_wav(path: str, rate: int = 44100, channels: int = 2, duration_sec: float = 0.5) -> None:
    """Write a sine wave + white noise WAV to *path*."""
    t = np.linspace(0, duration_sec, int(rate * duration_sec), endpoint=False)
    sine = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    noise = (0.1 * np.random.default_rng(seed=42).standard_normal(len(t))).astype(np.float32)
    signal = sine + noise
    if channels == 1:
        sf.write(str(path), signal, rate, subtype="PCM_16")
    else:
        stereo = np.column_stack([signal, signal * 0.8])
        sf.write(str(path), stereo, rate, subtype="PCM_16")


class TestPreprocessAudioStereoToMono:
    def test_stereo_input_produces_mono_output(self, tmp_path):
        """preprocess_audio converts stereo WAV to mono output."""
        input_wav = tmp_path / "input_stereo.wav"
        output_wav = tmp_path / "output.wav"
        _make_sine_wav(str(input_wav), rate=44100, channels=2)

        preprocess_audio(str(input_wav), str(output_wav))

        data, _ = sf.read(str(output_wav))
        assert data.ndim == 1, "Output should be mono (1D array)"

    def test_output_sample_rate_is_16khz(self, tmp_path):
        """preprocess_audio resamples output to 16kHz."""
        input_wav = tmp_path / "input_44k.wav"
        output_wav = tmp_path / "output.wav"
        _make_sine_wav(str(input_wav), rate=44100, channels=2)

        preprocess_audio(str(input_wav), str(output_wav))

        _, rate = sf.read(str(output_wav))
        assert rate == 16000, f"Expected 16000 Hz, got {rate}"

    def test_denoising_changes_audio_content(self, tmp_path):
        """preprocess_audio changes audio data (denoising modifies signal)."""
        input_wav = tmp_path / "noisy.wav"
        output_wav = tmp_path / "cleaned.wav"
        _make_noisy_wav(str(input_wav), rate=44100, channels=2)

        preprocess_audio(str(input_wav), str(output_wav))

        # Read output and compare against the raw resampled mono input
        out_data, _ = sf.read(str(output_wav))
        in_data_2d, _ = sf.read(str(input_wav), always_2d=True)
        in_mono = in_data_2d.mean(axis=1)
        # Resample input for fair comparison
        import scipy.signal
        n_samples = int(len(in_mono) * 16000 / 44100)
        in_resampled = scipy.signal.resample(in_mono, n_samples).astype(np.float32)

        # Output should differ from raw resampled (denoising applied)
        assert not np.allclose(out_data.astype(np.float32), in_resampled, atol=1e-4), (
            "Denoised output should differ from raw resampled audio"
        )


class TestPreprocessAudioAlreadyMono16k:
    def test_already_mono_16khz_no_error(self, tmp_path):
        """preprocess_audio handles already-mono 16kHz input without error."""
        input_wav = tmp_path / "input_16k_mono.wav"
        output_wav = tmp_path / "output.wav"
        _make_sine_wav(str(input_wav), rate=16000, channels=1)

        # Should not raise
        preprocess_audio(str(input_wav), str(output_wav))

        _, rate = sf.read(str(output_wav))
        assert rate == 16000

    def test_already_mono_16khz_output_is_mono(self, tmp_path):
        """preprocess_audio on already-mono 16kHz input produces mono output."""
        input_wav = tmp_path / "input_16k_mono.wav"
        output_wav = tmp_path / "output.wav"
        _make_sine_wav(str(input_wav), rate=16000, channels=1)

        preprocess_audio(str(input_wav), str(output_wav))

        data, _ = sf.read(str(output_wav))
        assert data.ndim == 1

    def test_output_file_created(self, tmp_path):
        """preprocess_audio creates the output file."""
        input_wav = tmp_path / "input.wav"
        output_wav = tmp_path / "output.wav"
        _make_sine_wav(str(input_wav), rate=44100, channels=2)

        preprocess_audio(str(input_wav), str(output_wav))

        assert output_wav.exists(), "Output file should be created"

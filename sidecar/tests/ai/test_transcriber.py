"""Tests for transcriber — mlx-whisper wrapper with Belle Chinese model."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import soundfile as sf

from models.ai_events import TranscriptSegment


def _make_mono_16k_wav(path: str, duration_sec: float = 0.5) -> None:
    """Write a 16kHz mono sine WAV (already preprocessed) to *path*."""
    rate = 16000
    t = np.linspace(0, duration_sec, int(rate * duration_sec), endpoint=False)
    sine = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    sf.write(str(path), sine, rate, subtype="PCM_16")


# Synthetic mlx_whisper.transcribe return value
_FAKE_MLX_RESULT = {
    "segments": [
        {"start": 0.0, "end": 2.5, "text": "你好世界"},
        {"start": 2.6, "end": 5.0, "text": "  "},  # empty after strip — should be filtered
        {"start": 5.1, "end": 8.0, "text": "歡迎來到直播間"},  # Traditional — should normalize
    ]
}


class TestTranscribeAudioReturnType:
    @patch("ai.stt.transcriber.mlx_whisper")
    @patch("ai.stt.transcriber.preprocess_audio")
    def test_returns_list_of_transcript_segments(self, mock_preprocess, mock_mlx_whisper, tmp_path):
        """transcribe_audio returns list of TranscriptSegment objects."""
        mock_mlx_whisper.transcribe.return_value = _FAKE_MLX_RESULT
        wav_path = tmp_path / "audio.wav"
        _make_mono_16k_wav(str(wav_path))

        from ai.stt.transcriber import transcribe_audio
        result = transcribe_audio(str(wav_path), str(tmp_path))

        assert isinstance(result, list)
        for seg in result:
            assert isinstance(seg, TranscriptSegment)

    @patch("ai.stt.transcriber.mlx_whisper")
    @patch("ai.stt.transcriber.preprocess_audio")
    def test_calls_preprocess_audio_before_transcription(self, mock_preprocess, mock_mlx_whisper, tmp_path):
        """transcribe_audio calls preprocess_audio before calling mlx_whisper."""
        mock_mlx_whisper.transcribe.return_value = _FAKE_MLX_RESULT
        call_order = []
        mock_preprocess.side_effect = lambda *a, **kw: call_order.append("preprocess")
        mock_mlx_whisper.transcribe.side_effect = lambda *a, **kw: (
            call_order.append("transcribe") or _FAKE_MLX_RESULT
        )

        wav_path = tmp_path / "audio.wav"
        _make_mono_16k_wav(str(wav_path))

        from ai.stt.transcriber import transcribe_audio
        transcribe_audio(str(wav_path), str(tmp_path))

        assert call_order.index("preprocess") < call_order.index("transcribe"), (
            "preprocess_audio must be called before mlx_whisper.transcribe"
        )

    @patch("ai.stt.transcriber.mlx_whisper")
    @patch("ai.stt.transcriber.preprocess_audio")
    def test_normalizes_text_via_normalize_chinese(self, mock_preprocess, mock_mlx_whisper, tmp_path):
        """transcribe_audio normalizes Traditional Chinese to Simplified."""
        mock_mlx_whisper.transcribe.return_value = {
            "segments": [
                {"start": 0.0, "end": 2.0, "text": "歡迎來到直播間"}  # Traditional
            ]
        }
        wav_path = tmp_path / "audio.wav"
        _make_mono_16k_wav(str(wav_path))

        from ai.stt.transcriber import transcribe_audio
        result = transcribe_audio(str(wav_path), str(tmp_path))

        assert len(result) == 1
        # "歡迎" (Traditional) -> "欢迎" (Simplified)
        assert "欢迎" in result[0].text, f"Expected Simplified Chinese, got: {result[0].text}"

    @patch("ai.stt.transcriber.mlx_whisper")
    @patch("ai.stt.transcriber.preprocess_audio")
    def test_filters_empty_segments(self, mock_preprocess, mock_mlx_whisper, tmp_path):
        """transcribe_audio filters out segments with empty/whitespace text."""
        mock_mlx_whisper.transcribe.return_value = {
            "segments": [
                {"start": 0.0, "end": 1.0, "text": "  "},   # whitespace only
                {"start": 1.0, "end": 2.0, "text": ""},     # empty
                {"start": 2.0, "end": 3.0, "text": "你好"},  # valid
            ]
        }
        wav_path = tmp_path / "audio.wav"
        _make_mono_16k_wav(str(wav_path))

        from ai.stt.transcriber import transcribe_audio
        result = transcribe_audio(str(wav_path), str(tmp_path))

        assert len(result) == 1
        assert result[0].text == "你好"

    @patch("ai.stt.transcriber.mlx_whisper")
    @patch("ai.stt.transcriber.preprocess_audio")
    def test_writes_transcript_jsonl(self, mock_preprocess, mock_mlx_whisper, tmp_path):
        """transcribe_audio writes transcript.jsonl with one JSON line per segment."""
        mock_mlx_whisper.transcribe.return_value = {
            "segments": [
                {"start": 0.0, "end": 2.5, "text": "你好世界"},
                {"start": 2.6, "end": 5.0, "text": "直播开始了"},
            ]
        }
        wav_path = tmp_path / "audio.wav"
        _make_mono_16k_wav(str(wav_path))

        from ai.stt.transcriber import transcribe_audio
        transcribe_audio(str(wav_path), str(tmp_path))

        jsonl_path = tmp_path / "transcript.jsonl"
        assert jsonl_path.exists(), "transcript.jsonl should be created in output_dir"

        lines = jsonl_path.read_text().strip().split("\n")
        assert len(lines) == 2

        for line in lines:
            obj = json.loads(line)
            assert "start" in obj
            assert "end" in obj
            assert "text" in obj

    @patch("ai.stt.transcriber.mlx_whisper")
    @patch("ai.stt.transcriber.preprocess_audio")
    def test_transcript_jsonl_contains_segment_data(self, mock_preprocess, mock_mlx_whisper, tmp_path):
        """transcript.jsonl entries contain correct segment values."""
        mock_mlx_whisper.transcribe.return_value = {
            "segments": [
                {"start": 1.5, "end": 4.0, "text": "你好"}
            ]
        }
        wav_path = tmp_path / "audio.wav"
        _make_mono_16k_wav(str(wav_path))

        from ai.stt.transcriber import transcribe_audio
        transcribe_audio(str(wav_path), str(tmp_path))

        jsonl_path = tmp_path / "transcript.jsonl"
        obj = json.loads(jsonl_path.read_text().strip())
        assert obj["start"] == 1.5
        assert obj["end"] == 4.0
        assert obj["text"] == "你好"

    @patch("ai.stt.transcriber.mlx_whisper")
    @patch("ai.stt.transcriber.preprocess_audio")
    def test_empty_transcription_returns_empty_list(self, mock_preprocess, mock_mlx_whisper, tmp_path):
        """transcribe_audio returns empty list when all segments are empty/filtered."""
        mock_mlx_whisper.transcribe.return_value = {"segments": []}
        wav_path = tmp_path / "audio.wav"
        _make_mono_16k_wav(str(wav_path))

        from ai.stt.transcriber import transcribe_audio
        result = transcribe_audio(str(wav_path), str(tmp_path))

        assert result == []

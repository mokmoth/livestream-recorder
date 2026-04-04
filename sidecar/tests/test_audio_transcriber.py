"""Tests for the audio transcription pipeline."""

import os
import tempfile
import time
import wave
import struct

import pytest
from unittest.mock import MagicMock, patch

from analysis.audio_transcriber import AudioTranscriber
from analysis.storage import ExtractionDB


def _create_silent_wav(path: str, duration_secs: float = 5.0, sample_rate: int = 16000) -> None:
    n_frames = int(sample_rate * duration_secs)
    with wave.open(path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{n_frames}h", *([0] * n_frames)))


@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        audio_path = os.path.join(tmpdir, "audio.wav")
        _create_silent_wav(audio_path, duration_secs=5.0)
        yield {"db": db, "audio_path": audio_path, "tmpdir": tmpdir}
        db.close()


def test_transcriber_processes_audio(env):
    mock_client = MagicMock()
    mock_client.available = True
    mock_client.transcribe_audio.return_value = {"text": "test transcript", "confidence": 0.9}

    transcriber = AudioTranscriber(
        audio_path=env["audio_path"],
        db=env["db"],
        cloud_client=mock_client,
        segment_duration=2.0,
        session_start=time.monotonic(),
    )
    transcriber.process_file()

    rows = env["db"].query_transcripts(0.0, 100.0)
    assert len(rows) >= 1
    assert rows[0]["text"] == "test transcript"
    assert rows[0]["source"] == "cloud"


def test_transcriber_fallback_to_pending_when_no_engine(env):
    mock_client = MagicMock()
    mock_client.available = False

    transcriber = AudioTranscriber(
        audio_path=env["audio_path"],
        db=env["db"],
        cloud_client=mock_client,
        segment_duration=2.0,
        session_start=time.monotonic(),
    )

    with patch("analysis.audio_transcriber._has_local_whisper", return_value=False):
        transcriber.process_file()

    rows = env["db"].query_transcripts(0.0, 100.0)
    assert len(rows) >= 1
    assert all(r["source"] == "pending" for r in rows)


def test_transcriber_updates_status(env):
    mock_client = MagicMock()
    mock_client.available = True
    mock_client.transcribe_audio.return_value = {"text": "ok", "confidence": 0.9}

    transcriber = AudioTranscriber(
        audio_path=env["audio_path"],
        db=env["db"],
        cloud_client=mock_client,
        segment_duration=2.0,
        session_start=time.monotonic(),
    )
    transcriber.process_file()

    status = env["db"].get_status("audio")
    assert status is not None
    assert status["status"] == "done"

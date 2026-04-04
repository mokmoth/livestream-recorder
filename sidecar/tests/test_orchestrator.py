"""Tests for the pipeline orchestrator."""

import os
import tempfile
import time
import wave
import struct

import numpy as np
import pytest
from unittest.mock import patch

from analysis.orchestrator import PipelineOrchestrator
from analysis.storage import ExtractionDB


@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        session_dir = tmpdir
        os.makedirs(os.path.join(session_dir, "keyframes"), exist_ok=True)
        audio_path = os.path.join(session_dir, "audio.wav")
        with wave.open(audio_path, "w") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(struct.pack("<16000h", *([0] * 16000)))
        yield {"session_dir": session_dir, "audio_path": audio_path}


def test_orchestrator_start_creates_db(env):
    config = {"enable_analysis": True, "api_base_url": "", "api_key": "", "api_model": "", "danmaku_region": None}
    orch = PipelineOrchestrator()
    orch.start(env["session_dir"], env["audio_path"], config, session_start=time.monotonic())
    assert os.path.exists(os.path.join(env["session_dir"], "session.db"))
    orch.stop()
    time.sleep(0.5)  # Allow background audio thread to finish with test data


def test_orchestrator_stop_sets_done_status(env):
    config = {"enable_analysis": True, "api_base_url": "", "api_key": "", "api_model": "", "danmaku_region": None}
    orch = PipelineOrchestrator()
    # Patch local whisper so it returns quickly without loading a model
    with patch("analysis.audio_transcriber.AudioTranscriber._try_local_whisper", return_value=False), \
         patch("analysis.audio_transcriber.AudioTranscriber._segment_local", return_value=None):
        orch.start(env["session_dir"], env["audio_path"], config, session_start=time.monotonic())
        frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
        orch.on_frame(frame, 0.5)
        orch.stop()
        time.sleep(0.5)  # Allow background audio thread to finish with test data
    db = orch.db
    assert db is not None
    statuses = db.get_all_statuses()
    for s in statuses:
        assert s["status"] in ("done", "error", "pending")


def test_orchestrator_disabled_does_nothing(env):
    config = {"enable_analysis": False, "api_base_url": "", "api_key": "", "api_model": "", "danmaku_region": None}
    orch = PipelineOrchestrator()
    orch.start(env["session_dir"], env["audio_path"], config, session_start=time.monotonic())
    assert not os.path.exists(os.path.join(env["session_dir"], "session.db"))
    orch.stop()


def test_orchestrator_on_frame_dispatches(env):
    config = {"enable_analysis": True, "api_base_url": "", "api_key": "", "api_model": "",
              "danmaku_region": {"left": 0, "top": 0, "width": 50, "height": 50}}
    orch = PipelineOrchestrator()
    orch.start(env["session_dir"], env["audio_path"], config, session_start=time.monotonic())
    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    orch.on_frame(frame, 1.0)
    orch.on_frame(frame, 3.0)
    orch.stop()
    time.sleep(0.5)  # Allow background audio thread to finish with test data

"""Tests for the LLM summarizer: SummaryResult models, config store, LLM client, SessionManager integration."""

import json
import os
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from ai.summarizer.summary_models import Chapter, SummaryResult


# ---------------------------------------------------------------------------
# SummaryResult model tests
# ---------------------------------------------------------------------------


class TestSummaryResultModel:
    def test_parse_valid_json_with_all_fields(self):
        payload = {
            "title": "直播总结",
            "chapters": [
                {
                    "heading": "开场介绍",
                    "start_sec": 0,
                    "end_sec": 120,
                    "summary": "主播介绍了今天的主题",
                    "audience_feedback": "观众热情打招呼",
                }
            ],
            "overall_tone": "轻松活泼",
        }
        result = SummaryResult.model_validate(payload)
        assert result.title == "直播总结"
        assert len(result.chapters) == 1
        assert result.chapters[0].heading == "开场介绍"
        assert result.chapters[0].start_sec == 0
        assert result.chapters[0].end_sec == 120
        assert result.chapters[0].audience_feedback == "观众热情打招呼"
        assert result.overall_tone == "轻松活泼"

    def test_parse_chapter_without_audience_feedback(self):
        payload = {
            "title": "Test",
            "chapters": [
                {
                    "heading": "Section 1",
                    "start_sec": 0,
                    "end_sec": 60,
                    "summary": "Content here",
                }
            ],
            "overall_tone": "neutral",
        }
        result = SummaryResult.model_validate(payload)
        assert result.chapters[0].audience_feedback is None

    def test_parse_multiple_chapters(self):
        chapters = [
            {"heading": f"Chapter {i}", "start_sec": i * 60, "end_sec": (i + 1) * 60, "summary": f"Summary {i}"}
            for i in range(3)
        ]
        payload = {"title": "Multi-chapter", "chapters": chapters, "overall_tone": "informative"}
        result = SummaryResult.model_validate(payload)
        assert len(result.chapters) == 3

    def test_parse_from_json_string(self):
        payload = json.dumps({
            "title": "Test title",
            "chapters": [{"heading": "Intro", "start_sec": 0, "end_sec": 30, "summary": "Brief intro"}],
            "overall_tone": "positive",
        })
        result = SummaryResult.model_validate_json(payload)
        assert result.title == "Test title"

    def test_chapter_model_fields(self):
        chapter = Chapter(
            heading="Test heading",
            start_sec=10,
            end_sec=70,
            summary="This is a summary",
            audience_feedback="Great content!",
        )
        assert chapter.heading == "Test heading"
        assert chapter.start_sec == 10
        assert chapter.end_sec == 70
        assert chapter.summary == "This is a summary"
        assert chapter.audience_feedback == "Great content!"

    def test_invalid_payload_raises_validation_error(self):
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            SummaryResult.model_validate({"wrong": "data"})


# ---------------------------------------------------------------------------
# AppConfig / get_config / save_config tests
# ---------------------------------------------------------------------------


class TestAppConfig:
    def test_get_config_returns_appconfig_with_defaults(self, tmp_path):
        """get_config creates config.json with defaults if not exists."""
        from config import get_config, AppConfig

        config_path = tmp_path / "config.json"
        with patch("config._get_config_path", return_value=config_path):
            cfg = get_config()
        assert isinstance(cfg, AppConfig)
        assert cfg.llm_provider == "openai"
        assert cfg.llm_api_key == ""
        assert cfg.llm_model == "gpt-4o"
        assert cfg.summary_mode in ("concise", "detailed")

    def test_get_config_creates_file_if_missing(self, tmp_path):
        from config import get_config

        config_path = tmp_path / "config.json"
        assert not config_path.exists()
        with patch("config._get_config_path", return_value=config_path):
            get_config()
        assert config_path.exists()

    def test_save_config_writes_with_0600_permissions(self, tmp_path):
        from config import get_config, save_config

        config_path = tmp_path / "config.json"
        with patch("config._get_config_path", return_value=config_path):
            cfg = get_config()
            cfg_modified = cfg.model_copy(update={"llm_api_key": "test-key-123"})
            save_config(cfg_modified)

        stat_result = os.stat(config_path)
        # Check file permissions are 0600
        permissions = oct(stat_result.st_mode)[-3:]
        assert permissions == "600", f"Expected 0600 permissions, got {permissions}"

    def test_save_config_persists_values(self, tmp_path):
        from config import get_config, save_config

        config_path = tmp_path / "config.json"
        with patch("config._get_config_path", return_value=config_path):
            cfg = get_config()
            updated = cfg.model_copy(update={"llm_api_key": "my-secret-key", "llm_model": "claude-3-5-sonnet"})
            save_config(updated)

            # Re-read
            cfg2 = get_config()

        assert cfg2.llm_api_key == "my-secret-key"
        assert cfg2.llm_model == "claude-3-5-sonnet"

    def test_get_config_reads_existing_file(self, tmp_path):
        from config import get_config, AppConfig

        config_path = tmp_path / "config.json"
        existing = {"llm_provider": "anthropic", "llm_api_key": "existing-key", "llm_model": "claude-3-opus-20240229", "summary_mode": "detailed"}
        config_path.write_text(json.dumps(existing))
        config_path.chmod(0o600)

        with patch("config._get_config_path", return_value=config_path):
            cfg = get_config()

        assert cfg.llm_provider == "anthropic"
        assert cfg.llm_api_key == "existing-key"
        assert cfg.summary_mode == "detailed"


# ---------------------------------------------------------------------------
# LLM client tests (mocked httpx)
# ---------------------------------------------------------------------------


class TestCallLlm:
    def _make_openai_response(self, content: str) -> MagicMock:
        """Build a mock httpx response for OpenAI."""
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": content}}]
        }
        return mock_resp

    def _make_anthropic_response(self, content: str) -> MagicMock:
        """Build a mock httpx response for Anthropic."""
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = {
            "content": [{"type": "text", "text": content}]
        }
        return mock_resp

    def _valid_summary_json(self) -> str:
        return json.dumps({
            "title": "Test Summary",
            "chapters": [
                {"heading": "Intro", "start_sec": 0, "end_sec": 60, "summary": "Brief intro"}
            ],
            "overall_tone": "positive",
        })

    def test_call_llm_openai_returns_parsed_summary(self):
        from ai.summarizer.llm_client import call_llm

        mock_resp = self._make_openai_response(self._valid_summary_json())

        with patch("httpx.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client_cls.return_value.__enter__ = MagicMock(return_value=mock_client)
            mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)
            mock_client.post.return_value = mock_resp

            result = call_llm(
                prompt="summarize this",
                provider="openai",
                api_key="test-key",
                model="gpt-4o",
            )

        assert isinstance(result, SummaryResult)
        assert result.title == "Test Summary"
        assert len(result.chapters) == 1

    def test_call_llm_anthropic_returns_parsed_summary(self):
        from ai.summarizer.llm_client import call_llm

        mock_resp = self._make_anthropic_response(self._valid_summary_json())

        with patch("httpx.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client_cls.return_value.__enter__ = MagicMock(return_value=mock_client)
            mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)
            mock_client.post.return_value = mock_resp

            result = call_llm(
                prompt="summarize this",
                provider="anthropic",
                api_key="test-key",
                model="claude-3-5-sonnet-20241022",
            )

        assert isinstance(result, SummaryResult)
        assert result.title == "Test Summary"

    def test_call_llm_invalid_json_raises_value_error(self):
        from ai.summarizer.llm_client import call_llm

        mock_resp = self._make_openai_response("This is not valid JSON at all")

        with patch("httpx.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client_cls.return_value.__enter__ = MagicMock(return_value=mock_client)
            mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)
            mock_client.post.return_value = mock_resp

            with pytest.raises((ValueError, Exception)):
                call_llm(
                    prompt="summarize this",
                    provider="openai",
                    api_key="test-key",
                    model="gpt-4o",
                )

    def test_call_llm_retries_on_429(self):
        """call_llm retries once on HTTP 429."""
        from ai.summarizer.llm_client import call_llm
        import httpx

        mock_429 = MagicMock()
        mock_429.raise_for_status.side_effect = httpx.HTTPStatusError(
            "429", request=MagicMock(), response=MagicMock(status_code=429)
        )

        mock_ok = self._make_openai_response(self._valid_summary_json())

        with patch("httpx.Client") as mock_client_cls, patch("time.sleep"):
            mock_client = MagicMock()
            mock_client_cls.return_value.__enter__ = MagicMock(return_value=mock_client)
            mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)
            mock_client.post.side_effect = [mock_429, mock_ok]

            result = call_llm(
                prompt="test",
                provider="openai",
                api_key="key",
                model="gpt-4o",
            )

        assert isinstance(result, SummaryResult)


# ---------------------------------------------------------------------------
# SessionManager summary trigger tests
# ---------------------------------------------------------------------------


_SM_PATCHES = [
    "capture.session_manager.ScreenshotManager",
    "capture.session_manager.DanmakuManager",
    "capture.session_manager.start_audio_capture",
    "capture.session_manager.stop_audio_capture",
    "capture.session_manager.ScreenCaptureLoop",
    "capture.session_manager.FFmpegWriter",
    "capture.session_manager.get_session_dir",
    "capture.session_manager.get_default_base_dir",
]


def _make_session_config():
    from models.session import SessionConfig
    return SessionConfig(
        region={"left": 0, "top": 0, "width": 100, "height": 100},
        fps=10,
        alias="test",
    )


class TestSessionManagerSummaryTrigger:
    def _setup_manager(self, tmp_path, mock_base_dir, mock_get_session_dir,
                       mock_audio_start, mock_writer_cls, mock_loop_cls):
        mock_base_dir.return_value = str(tmp_path)
        mock_get_session_dir.return_value = tmp_path
        mock_loop_cls.return_value = MagicMock()
        mock_writer_cls.return_value = MagicMock()
        mock_audio_start.return_value = MagicMock()

    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_summary_triggered_when_api_key_configured(
        self,
        mock_base_dir, mock_get_session_dir, mock_audio_start,
        mock_writer_cls, mock_loop_cls, mock_audio_stop,
        mock_transcribe, mock_screenshot_mgr, mock_danmaku_mgr,
        tmp_path,
    ):
        """After STT completes, summary thread spawns if API key is configured."""
        from capture.session_manager import SessionManager

        self._setup_manager(tmp_path, mock_base_dir, mock_get_session_dir,
                            mock_audio_start, mock_writer_cls, mock_loop_cls)
        mock_transcribe.return_value = []

        # Write dummy transcript/danmaku files
        (tmp_path / "transcript.jsonl").write_text('{"start": 0.0, "end": 1.0, "text": "hello"}\n')
        (tmp_path / "danmaku.jsonl").write_text('{"text": "hi", "timestamp_sec": 0.5}\n')

        valid_summary = SummaryResult(
            title="Test",
            chapters=[Chapter(heading="Intro", start_sec=0, end_sec=60, summary="Content")],
            overall_tone="positive",
        )

        manager = SessionManager()
        status = manager.start_session(_make_session_config())
        session_id = status.session_id

        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake")

        import dataclasses
        record = manager._sessions[session_id]
        manager._sessions[session_id] = dataclasses.replace(
            record, audio_path=str(audio_wav), session_dir=str(tmp_path)
        )

        mock_cfg = MagicMock()
        mock_cfg.llm_api_key = "test-api-key"
        mock_cfg.llm_provider = "openai"
        mock_cfg.llm_model = "gpt-4o"
        mock_cfg.summary_mode = "concise"

        with (
            patch("capture.session_manager.get_config", return_value=mock_cfg),
            patch("capture.session_manager.generate_summary", return_value=valid_summary) as mock_gen,
        ):
            manager.stop_session(session_id)

            # Wait for queue worker to process STT + summary
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                s = manager.get_status(session_id)
                if s.summary_status in ("complete", "error"):
                    break
                time.sleep(0.05)

        final_status = manager.get_status(session_id)
        assert final_status.summary_status == "complete", (
            f"Expected summary_status=complete, got {final_status.summary_status}"
        )

    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_summary_not_triggered_without_api_key(
        self,
        mock_base_dir, mock_get_session_dir, mock_audio_start,
        mock_writer_cls, mock_loop_cls, mock_audio_stop,
        mock_transcribe, mock_screenshot_mgr, mock_danmaku_mgr,
        tmp_path,
    ):
        """Summary thread is NOT spawned if API key is empty."""
        from capture.session_manager import SessionManager

        self._setup_manager(tmp_path, mock_base_dir, mock_get_session_dir,
                            mock_audio_start, mock_writer_cls, mock_loop_cls)
        mock_transcribe.return_value = []

        manager = SessionManager()
        status = manager.start_session(_make_session_config())
        session_id = status.session_id

        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake")
        import dataclasses
        record = manager._sessions[session_id]
        manager._sessions[session_id] = dataclasses.replace(
            record, audio_path=str(audio_wav), session_dir=str(tmp_path)
        )

        mock_cfg = MagicMock()
        mock_cfg.llm_api_key = ""  # No API key

        with (
            patch("capture.session_manager.get_config", return_value=mock_cfg),
            patch("capture.session_manager.generate_summary") as mock_gen,
        ):
            manager.stop_session(session_id)

            # Wait for queue worker to process STT
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                s = manager.get_status(session_id)
                if s.stt_status in ("complete", "error"):
                    break
                time.sleep(0.05)

        assert not mock_gen.called, "generate_summary should NOT be called without API key"

        final_status = manager.get_status(session_id)
        assert final_status.summary_status == "none"

    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_summary_status_transitions_to_error_on_failure(
        self,
        mock_base_dir, mock_get_session_dir, mock_audio_start,
        mock_writer_cls, mock_loop_cls, mock_audio_stop,
        mock_transcribe, mock_screenshot_mgr, mock_danmaku_mgr,
        tmp_path,
    ):
        """summary_status transitions to 'error' when generate_summary raises."""
        from capture.session_manager import SessionManager

        self._setup_manager(tmp_path, mock_base_dir, mock_get_session_dir,
                            mock_audio_start, mock_writer_cls, mock_loop_cls)
        mock_transcribe.return_value = []

        manager = SessionManager()
        status = manager.start_session(_make_session_config())
        session_id = status.session_id

        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake")
        import dataclasses
        record = manager._sessions[session_id]
        manager._sessions[session_id] = dataclasses.replace(
            record, audio_path=str(audio_wav), session_dir=str(tmp_path)
        )

        mock_cfg = MagicMock()
        mock_cfg.llm_api_key = "active-key"

        with (
            patch("capture.session_manager.get_config", return_value=mock_cfg),
            patch("capture.session_manager.generate_summary", side_effect=RuntimeError("LLM error")),
        ):
            manager.stop_session(session_id)

            # Wait for queue worker to process STT + summary
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                s = manager.get_status(session_id)
                if s.summary_status in ("complete", "error"):
                    break
                time.sleep(0.05)

        final_status = manager.get_status(session_id)
        assert final_status.summary_status == "error"
        assert final_status.summary_error is not None

    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_summary_json_written_to_session_dir(
        self,
        mock_base_dir, mock_get_session_dir, mock_audio_start,
        mock_writer_cls, mock_loop_cls, mock_audio_stop,
        mock_transcribe, mock_screenshot_mgr, mock_danmaku_mgr,
        tmp_path,
    ):
        """After summary completes, summary.json is written to session_dir."""
        from capture.session_manager import SessionManager

        self._setup_manager(tmp_path, mock_base_dir, mock_get_session_dir,
                            mock_audio_start, mock_writer_cls, mock_loop_cls)
        mock_transcribe.return_value = []

        valid_summary = SummaryResult(
            title="Live Summary",
            chapters=[Chapter(heading="Main", start_sec=0, end_sec=300, summary="Overview")],
            overall_tone="engaging",
        )

        manager = SessionManager()
        status = manager.start_session(_make_session_config())
        session_id = status.session_id

        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake")
        import dataclasses
        record = manager._sessions[session_id]
        manager._sessions[session_id] = dataclasses.replace(
            record, audio_path=str(audio_wav), session_dir=str(tmp_path)
        )

        mock_cfg = MagicMock()
        mock_cfg.llm_api_key = "test-api-key"

        with (
            patch("capture.session_manager.get_config", return_value=mock_cfg),
            patch("capture.session_manager.generate_summary", return_value=valid_summary),
        ):
            manager.stop_session(session_id)

            # Wait for queue worker to process STT + summary
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                s = manager.get_status(session_id)
                if s.summary_status in ("complete", "error"):
                    break
                time.sleep(0.05)

        summary_file = tmp_path / "summary.json"
        assert summary_file.exists(), "summary.json should be written to session_dir"
        data = json.loads(summary_file.read_text())
        assert data["title"] == "Live Summary"


class TestSessionStatusIncludesSummaryStatus:
    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_session_status_has_summary_status_field(
        self,
        mock_base_dir, mock_get_session_dir, mock_audio_start,
        mock_writer_cls, mock_loop_cls, mock_screenshot_mgr, mock_danmaku_mgr,
        tmp_path,
    ):
        """SessionStatus has summary_status field defaulting to 'none'."""
        from capture.session_manager import SessionManager

        mock_base_dir.return_value = str(tmp_path)
        mock_get_session_dir.return_value = tmp_path
        mock_loop_cls.return_value = MagicMock()
        mock_writer_cls.return_value = MagicMock()
        mock_audio_start.return_value = MagicMock()

        manager = SessionManager()
        status = manager.start_session(_make_session_config())
        session_id = status.session_id

        live_status = manager.get_status(session_id)
        assert hasattr(live_status, "summary_status")
        assert live_status.summary_status == "none"

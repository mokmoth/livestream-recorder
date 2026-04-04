"""Tests for the cloud API client."""

import pytest
from unittest.mock import patch, MagicMock

from analysis.cloud_api import CloudAPIClient


def test_client_creation():
    client = CloudAPIClient(provider="doubao", api_key="test-key")
    assert client.provider == "doubao"
    assert client.available is False  # Not yet probed


def test_client_no_key_is_unavailable():
    client = CloudAPIClient(provider="", api_key="")
    assert client.available is False


def test_health_check_success():
    client = CloudAPIClient(provider="doubao", api_key="test-key")
    with patch.object(client, "_probe", return_value=True):
        client.probe_availability()
        assert client.available is True


def test_health_check_failure():
    client = CloudAPIClient(provider="doubao", api_key="test-key")
    with patch.object(client, "_probe", return_value=False):
        client.probe_availability()
        assert client.available is False


def test_transcribe_audio_returns_result():
    client = CloudAPIClient(provider="doubao", api_key="test-key")
    client._available = True
    mock_result = {"text": "hello world", "confidence": 0.95}
    with patch.object(client, "_call_asr_api", return_value=mock_result):
        result = client.transcribe_audio(b"fake-audio-bytes")
        assert result["text"] == "hello world"


def test_transcribe_audio_unavailable_raises():
    client = CloudAPIClient(provider="doubao", api_key="test-key")
    client._available = False
    with pytest.raises(RuntimeError, match="not available"):
        client.transcribe_audio(b"fake-audio-bytes")


def test_ocr_image_returns_text():
    client = CloudAPIClient(provider="doubao", api_key="test-key")
    client._available = True
    with patch.object(client, "_call_vision_api", return_value="price: 99 yuan"):
        result = client.ocr_image(b"fake-image-bytes")
        assert result == "price: 99 yuan"


def test_detect_danmaku_region_returns_coords():
    client = CloudAPIClient(provider="doubao", api_key="test-key")
    client._available = True
    mock_region = {"left": 800, "top": 100, "width": 300, "height": 500}
    with patch.object(client, "_call_vision_api", return_value=mock_region):
        result = client.detect_danmaku_region(b"fake-screenshot")
        assert result["left"] == 800

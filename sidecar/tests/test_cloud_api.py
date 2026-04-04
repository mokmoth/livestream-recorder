"""Tests for the cloud API client."""

import pytest
from unittest.mock import patch

from analysis.cloud_api import CloudAPIClient


def test_client_creation():
    client = CloudAPIClient(
        base_url="https://example.com/v3",
        api_key="test-key",
        model="test-model",
    )
    assert client.model == "test-model"
    assert client.available is False


def test_client_no_key_is_unavailable():
    client = CloudAPIClient(base_url="", api_key="", model="")
    assert client.available is False


def test_health_check_success():
    client = CloudAPIClient(base_url="https://example.com/v3", api_key="test-key", model="m")
    with patch.object(client, "_probe", return_value=True):
        client.probe_availability()
        assert client.available is True


def test_health_check_failure():
    client = CloudAPIClient(base_url="https://example.com/v3", api_key="test-key", model="m")
    with patch.object(client, "_probe", return_value=False):
        client.probe_availability()
        assert client.available is False


def test_transcribe_audio_always_raises():
    """ASR is not supported — should always raise to trigger local fallback."""
    client = CloudAPIClient(base_url="https://example.com/v3", api_key="k", model="m")
    client._available = True
    with pytest.raises(RuntimeError, match="local Whisper"):
        client.transcribe_audio(b"fake-audio")


def test_ocr_image_returns_text():
    client = CloudAPIClient(base_url="https://example.com/v3", api_key="k", model="m")
    client._available = True
    with patch.object(client, "_chat_with_image", return_value="price: 99 yuan"):
        result = client.ocr_image(b"fake-image-bytes")
        assert result == "price: 99 yuan"


def test_ocr_unavailable_raises():
    client = CloudAPIClient(base_url="https://example.com/v3", api_key="k", model="m")
    client._available = False
    with pytest.raises(RuntimeError, match="not available"):
        client.ocr_image(b"fake-image")


def test_detect_danmaku_region_returns_coords():
    client = CloudAPIClient(base_url="https://example.com/v3", api_key="k", model="m")
    client._available = True
    mock_json = '{"left": 800, "top": 100, "width": 300, "height": 500}'
    with patch.object(client, "_chat_with_image", return_value=mock_json):
        result = client.detect_danmaku_region(b"fake-screenshot")
        assert result["left"] == 800


def test_detect_danmaku_region_handles_null():
    client = CloudAPIClient(base_url="https://example.com/v3", api_key="k", model="m")
    client._available = True
    with patch.object(client, "_chat_with_image", return_value="null"):
        result = client.detect_danmaku_region(b"fake-screenshot")
        assert result is None

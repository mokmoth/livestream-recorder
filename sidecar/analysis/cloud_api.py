"""Cloud API client using OpenAI-compatible protocol.

Works with any provider that implements the OpenAI chat completions API:
Volcano Engine (Doubao), OpenAI, Moonshot, DeepSeek, etc.
"""

import base64
import json
from typing import Any, Optional

import httpx
from loguru import logger


class CloudAPIClient:
    """
    Generic OpenAI-compatible API client for vision/OCR tasks.

    Note: ASR (speech-to-text) is NOT supported via this client.
    Audio transcription should use local Whisper.

    Usage:
        client = CloudAPIClient(
            base_url="https://ark.cn-beijing.volces.com/api/coding/v3",
            api_key="your-key",
            model="doubao-seed-2.0-pro",
        )
        client.probe_availability()
        if client.available:
            text = client.ocr_image(image_bytes)
    """

    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._api_key = api_key
        self._available = False
        self._http = httpx.Client(timeout=60.0)

    @property
    def available(self) -> bool:
        return self._available and bool(self._api_key) and bool(self.base_url)

    def probe_availability(self) -> None:
        """Check if the API endpoint is reachable."""
        if not self._api_key or not self.base_url:
            self._available = False
            return
        self._available = self._probe()

    def _probe(self) -> bool:
        try:
            url = f"{self.base_url}/models"
            resp = self._http.get(url, headers=self._auth_headers(), timeout=10.0)
            return resp.status_code < 500
        except Exception as exc:
            logger.debug("Cloud API probe failed: {}", exc)
            return False

    def transcribe_audio(self, audio_bytes: bytes) -> dict[str, Any]:
        """
        ASR is not supported by OpenAI-compatible chat APIs.
        Always raises RuntimeError to trigger local fallback.
        """
        raise RuntimeError("Cloud ASR not supported — use local Whisper")

    def ocr_image(
        self,
        image_bytes: bytes,
        prompt: str = "请提取这张图片中所有可见的文字内容。只返回提取到的文字，不要其他解释。",
    ) -> str:
        """Send an image to the vision model for OCR."""
        if not self.available:
            raise RuntimeError("Cloud API not available")
        return self._chat_with_image(image_bytes, prompt)

    def detect_danmaku_region(self, screenshot_bytes: bytes) -> Optional[dict]:
        """Ask the vision model to detect the danmaku/comment region."""
        if not self.available:
            return None
        prompt = (
            "这是一个直播画面的截图。请识别画面中弹幕/评论/聊天区域的位置。"
            "只返回一个JSON对象，格式为: {\"left\": 数字, \"top\": 数字, \"width\": 数字, \"height\": 数字}，单位为像素。"
            "如果没有找到评论区域，返回 null。"
        )
        try:
            result_text = self._chat_with_image(screenshot_bytes, prompt)
            # Try to parse JSON from the response
            # Strip markdown code block if present
            text = result_text.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            if text.lower() == "null":
                return None
            return json.loads(text)
        except (json.JSONDecodeError, Exception) as exc:
            logger.warning("Failed to parse danmaku region response: {}", exc)
            return None

    def _auth_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _chat_with_image(self, image_bytes: bytes, prompt: str) -> str:
        """Send a chat completion request with an image attachment."""
        url = f"{self.base_url}/chat/completions"
        b64_image = base64.b64encode(image_bytes).decode()

        body = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{b64_image}",
                            },
                        },
                    ],
                }
            ],
            "max_tokens": 2048,
        }

        resp = self._http.post(url, headers=self._auth_headers(), json=body)
        resp.raise_for_status()
        data = resp.json()

        choices = data.get("choices", [])
        if not choices:
            return ""
        return choices[0].get("message", {}).get("content", "")

    def close(self) -> None:
        self._http.close()

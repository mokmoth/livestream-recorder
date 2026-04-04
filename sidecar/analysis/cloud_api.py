"""Cloud API client for ASR and vision/OCR services.

Supports multiple providers (doubao, qwen, openai, etc.) with a unified interface.
"""

import base64
from typing import Any, Optional

import httpx
from loguru import logger

_PROVIDER_CONFIG: dict[str, dict[str, str]] = {
    "doubao": {
        "asr_url": "https://openspeech.bytedance.com/api/v1/asr",
        "vision_url": "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
    },
    "qwen": {
        "asr_url": "https://dashscope.aliyuncs.com/api/v1/services/paraformer/asr",
        "vision_url": "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation",
    },
    "openai": {
        "asr_url": "https://api.openai.com/v1/audio/transcriptions",
        "vision_url": "https://api.openai.com/v1/chat/completions",
    },
}


class CloudAPIClient:
    def __init__(self, provider: str, api_key: str) -> None:
        self.provider = provider
        self._api_key = api_key
        self._available = False
        self._config = _PROVIDER_CONFIG.get(provider, {})
        self._http = httpx.Client(timeout=30.0)

    @property
    def available(self) -> bool:
        return self._available and bool(self._api_key)

    def probe_availability(self) -> None:
        if not self._api_key or not self._config:
            self._available = False
            return
        self._available = self._probe()

    def _probe(self) -> bool:
        try:
            url = self._config.get("vision_url", "")
            if not url:
                return False
            resp = self._http.head(url, headers=self._auth_headers(), timeout=5.0)
            return resp.status_code < 500
        except Exception as exc:
            logger.debug("Cloud API probe failed: {}", exc)
            return False

    def transcribe_audio(self, audio_bytes: bytes) -> dict[str, Any]:
        if not self.available:
            raise RuntimeError(f"Cloud API ({self.provider}) not available")
        return self._call_asr_api(audio_bytes)

    def ocr_image(self, image_bytes: bytes, prompt: str = "Extract all visible text from this image. Return only the extracted text, nothing else.") -> str:
        if not self.available:
            raise RuntimeError(f"Cloud API ({self.provider}) not available")
        return self._call_vision_api(image_bytes, prompt)

    def detect_danmaku_region(self, screenshot_bytes: bytes) -> Optional[dict]:
        if not self.available:
            return None
        prompt = (
            "This is a screenshot of a livestream. Identify the comment/danmaku/chat area. "
            "Return ONLY a JSON object with keys: left, top, width, height (in pixels). "
            "If no comment area is visible, return null."
        )
        return self._call_vision_api(screenshot_bytes, prompt)

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

    def _call_asr_api(self, audio_bytes: bytes) -> dict[str, Any]:
        url = self._config.get("asr_url", "")
        b64_audio = base64.b64encode(audio_bytes).decode()
        if self.provider == "openai":
            resp = self._http.post(url, headers={"Authorization": f"Bearer {self._api_key}"}, files={"file": ("audio.wav", audio_bytes, "audio/wav")}, data={"model": "whisper-1", "language": "zh"})
            resp.raise_for_status()
            data = resp.json()
            return {"text": data.get("text", ""), "confidence": 0.9}
        else:
            resp = self._http.post(url, headers=self._auth_headers(), json={"audio": b64_audio, "format": "wav", "language": "zh"})
            resp.raise_for_status()
            data = resp.json()
            return {"text": data.get("text", data.get("result", "")), "confidence": data.get("confidence", 0.9)}

    def _call_vision_api(self, image_bytes: bytes, prompt: str) -> Any:
        url = self._config.get("vision_url", "")
        b64_image = base64.b64encode(image_bytes).decode()
        body = {"model": self._vision_model(), "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_image}"}}]}], "max_tokens": 1024}
        resp = self._http.post(url, headers=self._auth_headers(), json=body)
        resp.raise_for_status()
        data = resp.json()
        return data.get("choices", [{}])[0].get("message", {}).get("content", "")

    def _vision_model(self) -> str:
        return {"doubao": "doubao-vision-pro", "qwen": "qwen-vl-max", "openai": "gpt-4o"}.get(self.provider, "default")

    def close(self) -> None:
        self._http.close()

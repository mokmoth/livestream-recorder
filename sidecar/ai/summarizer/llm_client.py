"""Multi-provider LLM client for generating session summaries.

Supports:
  - OpenAI-compatible endpoints (provider="openai")
  - Anthropic Messages API (provider="anthropic")

Security: API keys are NEVER logged.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from ai.summarizer.prompt_builder import build_summary_prompt
from ai.summarizer.summary_models import SummaryResult

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

_TIMEOUT_SECONDS = 120
_RETRY_STATUS_CODES = {429, 500, 502, 503}
_RETRY_BACKOFF = 5  # seconds

_OPENAI_URL = "https://api.openai.com/v1/chat/completions"
_ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
_ANTHROPIC_VERSION = "2023-06-01"


def call_llm(
    prompt: str,
    provider: str,
    api_key: str,
    model: str,
) -> SummaryResult:
    """
    Call an LLM API and parse the response into a SummaryResult.

    Args:
        prompt: The full prompt string to send.
        provider: "openai" or "anthropic".
        api_key: API key (never logged).
        model: Model identifier string.

    Returns:
        Parsed SummaryResult.

    Raises:
        ValueError: If response JSON cannot be parsed into SummaryResult.
        httpx.HTTPError: If the request fails after retry.
    """
    with httpx.Client(timeout=_TIMEOUT_SECONDS) as client:
        return _call_with_retry(client, prompt, provider, api_key, model)


def _call_with_retry(
    client: httpx.Client,
    prompt: str,
    provider: str,
    api_key: str,
    model: str,
) -> SummaryResult:
    """Execute LLM call with a single retry on transient errors."""
    attempt = 0
    last_exc: Exception | None = None

    while attempt < 2:
        try:
            response = _do_request(client, prompt, provider, api_key, model)
            response.raise_for_status()
            return _parse_response(response, provider)
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code if exc.response is not None else 0
            if attempt == 0 and status in _RETRY_STATUS_CODES:
                logger.warning(
                    "LLM request returned %d, retrying after %ds backoff", status, _RETRY_BACKOFF
                )
                time.sleep(_RETRY_BACKOFF)
                last_exc = exc
                attempt += 1
                continue
            raise
        except Exception as exc:
            raise

    assert last_exc is not None
    raise last_exc


def _do_request(
    client: httpx.Client,
    prompt: str,
    provider: str,
    api_key: str,
    model: str,
) -> httpx.Response:
    """Build and send the HTTP request for the given provider."""
    if provider == "anthropic":
        return client.post(
            _ANTHROPIC_URL,
            headers={
                "x-api-key": api_key,
                "anthropic-version": _ANTHROPIC_VERSION,
                "content-type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 4096,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
    else:
        # OpenAI-compatible
        return client.post(
            _OPENAI_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "你是专业的直播内容分析师。请严格按照 JSON 格式输出。",
                    },
                    {"role": "user", "content": prompt},
                ],
                "response_format": {"type": "json_object"},
            },
        )


def _parse_response(response: httpx.Response, provider: str) -> SummaryResult:
    """Extract content string from provider response and validate into SummaryResult."""
    data = response.json()

    try:
        if provider == "anthropic":
            content_blocks = data.get("content", [])
            content = next(
                (block["text"] for block in content_blocks if block.get("type") == "text"),
                None,
            )
        else:
            # OpenAI-compatible
            choices = data.get("choices", [])
            content = choices[0]["message"]["content"] if choices else None

        if content is None:
            raise ValueError(f"No content in LLM response from provider '{provider}'")

        # Strip markdown code fences if present
        content = content.strip()
        if content.startswith("```"):
            lines = content.splitlines()
            # Remove first and last lines (```json ... ```)
            content = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

        return SummaryResult.model_validate_json(content)

    except (KeyError, IndexError, json.JSONDecodeError) as exc:
        raise ValueError(f"Failed to parse LLM response: {exc}") from exc


def generate_summary(session_dir: str) -> SummaryResult:
    """
    Generate a summary for a completed session.

    Reads transcript.jsonl and danmaku.jsonl from session_dir,
    calls the configured LLM provider, and returns the parsed result.

    Args:
        session_dir: Path to the session directory.

    Returns:
        SummaryResult with chapters, headings, and audience feedback.
    """
    from config import get_config

    config = get_config()
    transcript = _load_jsonl(Path(session_dir) / "transcript.jsonl")
    danmaku = _load_jsonl(Path(session_dir) / "danmaku.jsonl")

    prompt = build_summary_prompt(config.summary_mode, transcript, danmaku)

    return call_llm(
        prompt=prompt,
        provider=config.llm_provider,
        api_key=config.llm_api_key,
        model=config.llm_model,
    )


def _load_jsonl(path: Path) -> list[dict]:
    """Load a JSONL file, returning an empty list if it does not exist."""
    if not path.exists():
        return []
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                lines.append(json.loads(line))
            except json.JSONDecodeError:
                logger.debug("Skipping malformed JSONL line in %s", path)
    return lines

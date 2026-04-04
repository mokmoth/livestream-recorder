# Phase 1: Content Extraction Layer — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build three independent extraction pipelines (audio transcription, keyframe OCR, danmaku OCR) that run alongside recording and write timestamped results to per-session SQLite databases.

**Architecture:** Each pipeline runs in its own thread, receives frames/audio from the existing capture loop, and writes to a shared SQLite database via a thread-safe storage layer. A PipelineOrchestrator manages lifecycle and degradation (cloud → local → pending). The existing SessionManager is extended to optionally start the orchestrator.

**Tech Stack:** Python 3, sqlite3, httpx (cloud API), opencv-python-headless (frame comparison), faster-whisper (local ASR, optional), paddleocr (local OCR, optional)

---

## File Map

| File | Action | Responsibility |
|------|--------|---------------|
| `sidecar/analysis/__init__.py` | Create | Package init |
| `sidecar/analysis/storage.py` | Create | SQLite schema, thread-safe read/write |
| `sidecar/analysis/cloud_api.py` | Create | Cloud API client (ASR + vision/OCR) with health check |
| `sidecar/analysis/audio_transcriber.py` | Create | Audio pipeline: segment → ASR → transcripts table |
| `sidecar/analysis/frame_extractor.py` | Create | Video pipeline: sample → scene detect → OCR → keyframes table |
| `sidecar/analysis/danmaku_extractor.py` | Create | Danmaku pipeline: crop → OCR → dedup → danmaku table |
| `sidecar/analysis/orchestrator.py` | Create | Pipeline lifecycle, degradation, coordination |
| `sidecar/models/session.py` | Modify | Add analysis fields to SessionConfig |
| `sidecar/capture/session_manager.py` | Modify | Wire orchestrator into session start/stop |
| `sidecar/api/session.py` | Modify | Add extractions query + reprocess endpoints |
| `sidecar/requirements.txt` | Modify | Add opencv-python-headless, httpx |
| `sidecar/tests/test_extraction_storage.py` | Create | Storage layer tests |
| `sidecar/tests/test_cloud_api.py` | Create | Cloud API client tests |
| `sidecar/tests/test_audio_transcriber.py` | Create | Audio pipeline tests |
| `sidecar/tests/test_frame_extractor.py` | Create | Frame extractor tests |
| `sidecar/tests/test_danmaku_extractor.py` | Create | Danmaku extractor tests |
| `sidecar/tests/test_orchestrator.py` | Create | Orchestrator tests |
| `src/stores/sessionStore.ts` | Modify | Add analysis config fields |
| `src/lib/api.ts` | Modify | Add analysis config to startSession, add extractions query |
| `src/components/StreamPanel/CaptureControls.tsx` | Modify | Add analysis toggle + API config UI |

---

### Task 1: Structured Storage Layer

**Files:**
- Create: `sidecar/analysis/__init__.py`
- Create: `sidecar/analysis/storage.py`
- Create: `sidecar/tests/test_extraction_storage.py`

- [ ] **Step 1: Write the failing test**

Create `sidecar/tests/test_extraction_storage.py`:

```python
"""Tests for the extraction SQLite storage layer."""

import os
import tempfile

import pytest

from analysis.storage import ExtractionDB


@pytest.fixture
def db():
    """Create a temporary ExtractionDB for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "session.db")
        database = ExtractionDB(db_path)
        yield database
        database.close()


def test_create_tables(db: ExtractionDB):
    """DB initialization creates all four tables."""
    tables = db.list_tables()
    assert "transcripts" in tables
    assert "keyframes" in tables
    assert "danmaku" in tables
    assert "extraction_status" in tables


def test_insert_and_query_transcript(db: ExtractionDB):
    db.insert_transcript(start_time=0.0, end_time=30.0, text="hello world", confidence=0.95, source="cloud")
    rows = db.query_transcripts(from_time=0.0, to_time=60.0)
    assert len(rows) == 1
    assert rows[0]["text"] == "hello world"
    assert rows[0]["start_time"] == 0.0
    assert rows[0]["source"] == "cloud"


def test_insert_and_query_keyframe(db: ExtractionDB):
    db.insert_keyframe(timestamp=5.0, image_path="/tmp/frame.png", ocr_text="price: 99", scene_score=0.8, source="local")
    rows = db.query_keyframes(from_time=0.0, to_time=10.0)
    assert len(rows) == 1
    assert rows[0]["ocr_text"] == "price: 99"


def test_insert_and_query_danmaku(db: ExtractionDB):
    db.insert_danmaku(timestamp=12.5, text="nice product!", source="cloud")
    rows = db.query_danmaku(from_time=10.0, to_time=20.0)
    assert len(rows) == 1
    assert rows[0]["text"] == "nice product!"


def test_extraction_status_lifecycle(db: ExtractionDB):
    db.set_status("audio", "running")
    status = db.get_status("audio")
    assert status["status"] == "running"
    assert status["progress"] == 0.0

    db.set_status("audio", "done", progress=1.0)
    status = db.get_status("audio")
    assert status["status"] == "done"
    assert status["progress"] == 1.0


def test_extraction_status_error(db: ExtractionDB):
    db.set_status("video", "error", error_msg="OCR engine crashed")
    status = db.get_status("video")
    assert status["status"] == "error"
    assert status["error_msg"] == "OCR engine crashed"


def test_query_transcripts_time_range_filter(db: ExtractionDB):
    db.insert_transcript(0.0, 30.0, "first", 0.9, "cloud")
    db.insert_transcript(30.0, 60.0, "second", 0.9, "cloud")
    db.insert_transcript(60.0, 90.0, "third", 0.9, "cloud")
    rows = db.query_transcripts(from_time=25.0, to_time=65.0)
    assert len(rows) == 2
    texts = [r["text"] for r in rows]
    assert "first" in texts
    assert "second" in texts


def test_thread_safety(db: ExtractionDB):
    """Multiple threads can write without errors."""
    import threading

    def writer(pipeline: str):
        for i in range(20):
            db.insert_danmaku(timestamp=float(i), text=f"{pipeline}-{i}", source="test")

    threads = [threading.Thread(target=writer, args=(f"t{i}",)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    rows = db.query_danmaku(from_time=0.0, to_time=100.0)
    assert len(rows) == 80
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd sidecar && python3 -m pytest tests/test_extraction_storage.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'analysis'`

- [ ] **Step 3: Write the implementation**

Create `sidecar/analysis/__init__.py`:

```python
"""Content extraction analysis package."""
```

Create `sidecar/analysis/storage.py`:

```python
"""Thread-safe SQLite storage for extraction results."""

import sqlite3
import threading
from typing import Optional


class ExtractionDB:
    """
    Per-session SQLite database for storing extraction pipeline results.

    Thread-safe: uses a threading lock around all write operations.
    All timestamps are seconds relative to recording start.
    """

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self) -> None:
        cursor = self._conn.cursor()
        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS transcripts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                start_time REAL NOT NULL,
                end_time REAL NOT NULL,
                text TEXT NOT NULL,
                confidence REAL,
                source TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS keyframes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL NOT NULL,
                image_path TEXT NOT NULL,
                ocr_text TEXT,
                scene_score REAL,
                source TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS danmaku (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL NOT NULL,
                text TEXT NOT NULL,
                source TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS extraction_status (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pipeline TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,
                progress REAL DEFAULT 0.0,
                error_msg TEXT
            );
        """)
        self._conn.commit()

    def list_tables(self) -> list[str]:
        cursor = self._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        return [row[0] for row in cursor.fetchall()]

    # -- Transcripts --

    def insert_transcript(
        self, start_time: float, end_time: float, text: str,
        confidence: float, source: str,
    ) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO transcripts (start_time, end_time, text, confidence, source) VALUES (?, ?, ?, ?, ?)",
                (start_time, end_time, text, confidence, source),
            )
            self._conn.commit()

    def query_transcripts(self, from_time: float, to_time: float) -> list[dict]:
        cursor = self._conn.execute(
            "SELECT * FROM transcripts WHERE start_time < ? AND end_time > ? ORDER BY start_time",
            (to_time, from_time),
        )
        return [dict(row) for row in cursor.fetchall()]

    # -- Keyframes --

    def insert_keyframe(
        self, timestamp: float, image_path: str, ocr_text: Optional[str],
        scene_score: float, source: str,
    ) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO keyframes (timestamp, image_path, ocr_text, scene_score, source) VALUES (?, ?, ?, ?, ?)",
                (timestamp, image_path, ocr_text, scene_score, source),
            )
            self._conn.commit()

    def query_keyframes(self, from_time: float, to_time: float) -> list[dict]:
        cursor = self._conn.execute(
            "SELECT * FROM keyframes WHERE timestamp >= ? AND timestamp <= ? ORDER BY timestamp",
            (from_time, to_time),
        )
        return [dict(row) for row in cursor.fetchall()]

    # -- Danmaku --

    def insert_danmaku(self, timestamp: float, text: str, source: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO danmaku (timestamp, text, source) VALUES (?, ?, ?)",
                (timestamp, text, source),
            )
            self._conn.commit()

    def query_danmaku(self, from_time: float, to_time: float) -> list[dict]:
        cursor = self._conn.execute(
            "SELECT * FROM danmaku WHERE timestamp >= ? AND timestamp <= ? ORDER BY timestamp",
            (from_time, to_time),
        )
        return [dict(row) for row in cursor.fetchall()]

    # -- Extraction Status --

    def set_status(
        self, pipeline: str, status: str,
        progress: float = 0.0, error_msg: Optional[str] = None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO extraction_status (pipeline, status, progress, error_msg)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(pipeline) DO UPDATE SET status=?, progress=?, error_msg=?""",
                (pipeline, status, progress, error_msg, status, progress, error_msg),
            )
            self._conn.commit()

    def get_status(self, pipeline: str) -> Optional[dict]:
        cursor = self._conn.execute(
            "SELECT * FROM extraction_status WHERE pipeline = ?", (pipeline,)
        )
        row = cursor.fetchone()
        return dict(row) if row else None

    def get_all_statuses(self) -> list[dict]:
        cursor = self._conn.execute("SELECT * FROM extraction_status ORDER BY pipeline")
        return [dict(row) for row in cursor.fetchall()]

    def close(self) -> None:
        self._conn.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd sidecar && python3 -m pytest tests/test_extraction_storage.py -v`
Expected: All 8 tests PASS

- [ ] **Step 5: Commit**

```bash
git add sidecar/analysis/__init__.py sidecar/analysis/storage.py sidecar/tests/test_extraction_storage.py
git commit -m "feat(phase1): extraction storage layer with SQLite per-session DB"
```

---

### Task 2: Cloud API Client

**Files:**
- Create: `sidecar/analysis/cloud_api.py`
- Create: `sidecar/tests/test_cloud_api.py`
- Modify: `sidecar/requirements.txt`

- [ ] **Step 1: Add httpx to requirements (if not present) and opencv**

Add to `sidecar/requirements.txt`:

```
httpx>=0.27
opencv-python-headless>=4.9
```

- [ ] **Step 2: Write the failing test**

Create `sidecar/tests/test_cloud_api.py`:

```python
"""Tests for the cloud API client."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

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
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd sidecar && python3 -m pytest tests/test_cloud_api.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'analysis.cloud_api'`

- [ ] **Step 4: Write the implementation**

Create `sidecar/analysis/cloud_api.py`:

```python
"""Cloud API client for ASR and vision/OCR services.

Supports multiple providers (doubao, qwen, openai, etc.) with a unified interface.
Provider-specific request/response handling is isolated in private methods.
"""

import base64
from typing import Any, Optional

import httpx
from loguru import logger


# Provider endpoint configurations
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
    """
    Unified client for cloud ASR and vision APIs.

    Usage:
        client = CloudAPIClient(provider="doubao", api_key="sk-...")
        client.probe_availability()
        if client.available:
            result = client.transcribe_audio(audio_bytes)
            text = client.ocr_image(image_bytes)
    """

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
        """Probe whether the cloud API is reachable and the key is valid."""
        if not self._api_key or not self._config:
            self._available = False
            return
        self._available = self._probe()

    def _probe(self) -> bool:
        """Quick health check — try a minimal API call."""
        try:
            # Simple connectivity check to the provider's domain
            url = self._config.get("vision_url", "")
            if not url:
                return False
            resp = self._http.head(url, headers=self._auth_headers(), timeout=5.0)
            # Any response (even 4xx) means the service is reachable
            return resp.status_code < 500
        except Exception as exc:
            logger.debug("Cloud API probe failed: {}", exc)
            return False

    def transcribe_audio(self, audio_bytes: bytes) -> dict[str, Any]:
        """
        Transcribe audio bytes to text using the cloud ASR API.

        Returns: {"text": str, "confidence": float}
        Raises: RuntimeError if client is not available.
        """
        if not self.available:
            raise RuntimeError(f"Cloud API ({self.provider}) not available")
        return self._call_asr_api(audio_bytes)

    def ocr_image(self, image_bytes: bytes, prompt: str = "Extract all visible text from this image. Return only the extracted text, nothing else.") -> str:
        """
        OCR an image using the cloud vision API.

        Returns: extracted text string
        Raises: RuntimeError if client is not available.
        """
        if not self.available:
            raise RuntimeError(f"Cloud API ({self.provider}) not available")
        return self._call_vision_api(image_bytes, prompt)

    def detect_danmaku_region(self, screenshot_bytes: bytes) -> Optional[dict]:
        """
        Ask the vision API to detect the danmaku/comment region in a screenshot.

        Returns: {"left": int, "top": int, "width": int, "height": int} or None
        """
        if not self.available:
            return None
        prompt = (
            "This is a screenshot of a livestream. Identify the comment/danmaku/chat area. "
            "Return ONLY a JSON object with keys: left, top, width, height (in pixels). "
            "If no comment area is visible, return null."
        )
        return self._call_vision_api(screenshot_bytes, prompt)

    def _auth_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _call_asr_api(self, audio_bytes: bytes) -> dict[str, Any]:
        """Provider-specific ASR API call. Override per provider as needed."""
        url = self._config.get("asr_url", "")
        b64_audio = base64.b64encode(audio_bytes).decode()

        if self.provider == "openai":
            # OpenAI Whisper API uses multipart form
            resp = self._http.post(
                url,
                headers={"Authorization": f"Bearer {self._api_key}"},
                files={"file": ("audio.wav", audio_bytes, "audio/wav")},
                data={"model": "whisper-1", "language": "zh"},
            )
            resp.raise_for_status()
            data = resp.json()
            return {"text": data.get("text", ""), "confidence": 0.9}
        else:
            # Generic provider: send base64 audio
            resp = self._http.post(
                url,
                headers=self._auth_headers(),
                json={"audio": b64_audio, "format": "wav", "language": "zh"},
            )
            resp.raise_for_status()
            data = resp.json()
            return {"text": data.get("text", data.get("result", "")), "confidence": data.get("confidence", 0.9)}

    def _call_vision_api(self, image_bytes: bytes, prompt: str) -> Any:
        """Provider-specific vision API call."""
        url = self._config.get("vision_url", "")
        b64_image = base64.b64encode(image_bytes).decode()

        body = {
            "model": self._vision_model(),
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_image}"}},
                    ],
                }
            ],
            "max_tokens": 1024,
        }

        resp = self._http.post(url, headers=self._auth_headers(), json=body)
        resp.raise_for_status()
        data = resp.json()
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        return content

    def _vision_model(self) -> str:
        models = {
            "doubao": "doubao-vision-pro",
            "qwen": "qwen-vl-max",
            "openai": "gpt-4o",
        }
        return models.get(self.provider, "default")

    def close(self) -> None:
        self._http.close()
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd sidecar && python3 -m pytest tests/test_cloud_api.py -v`
Expected: All 8 tests PASS

- [ ] **Step 6: Commit**

```bash
git add sidecar/analysis/cloud_api.py sidecar/tests/test_cloud_api.py sidecar/requirements.txt
git commit -m "feat(phase1): cloud API client with ASR, OCR, and danmaku detection"
```

---

### Task 3: Audio Transcriber Pipeline

**Files:**
- Create: `sidecar/analysis/audio_transcriber.py`
- Create: `sidecar/tests/test_audio_transcriber.py`

- [ ] **Step 1: Write the failing test**

Create `sidecar/tests/test_audio_transcriber.py`:

```python
"""Tests for the audio transcription pipeline."""

import os
import tempfile
import time
import wave
import struct
import threading

import pytest
from unittest.mock import MagicMock, patch

from analysis.audio_transcriber import AudioTranscriber
from analysis.storage import ExtractionDB


def _create_silent_wav(path: str, duration_secs: float = 5.0, sample_rate: int = 16000) -> None:
    """Create a silent WAV file for testing."""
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
    """Transcriber reads audio file, calls ASR, writes to DB."""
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
    """When no cloud and no local engine, segments are marked pending."""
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd sidecar && python3 -m pytest tests/test_audio_transcriber.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'analysis.audio_transcriber'`

- [ ] **Step 3: Write the implementation**

Create `sidecar/analysis/audio_transcriber.py`:

```python
"""Audio transcription pipeline: segments audio and runs ASR."""

import wave
from typing import Optional

from loguru import logger

from analysis.cloud_api import CloudAPIClient
from analysis.storage import ExtractionDB


def _has_local_whisper() -> bool:
    """Check if faster-whisper is installed."""
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def _transcribe_local(audio_bytes: bytes) -> dict:
    """Transcribe audio using local faster-whisper."""
    from faster_whisper import WhisperModel
    import tempfile
    import os

    model = WhisperModel("base", device="cpu", compute_type="int8")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(audio_bytes)
        tmp_path = f.name

    try:
        segments, info = model.transcribe(tmp_path, language="zh")
        text = " ".join(seg.text for seg in segments)
        return {"text": text.strip(), "confidence": 0.8}
    finally:
        os.unlink(tmp_path)


class AudioTranscriber:
    """
    Reads an audio WAV file in segments and transcribes each segment.

    Degradation: cloud API → local whisper → mark as pending.
    Can run in a background thread for real-time processing.
    """

    def __init__(
        self,
        audio_path: str,
        db: ExtractionDB,
        cloud_client: CloudAPIClient,
        segment_duration: float = 30.0,
        session_start: float = 0.0,
    ) -> None:
        self._audio_path = audio_path
        self._db = db
        self._cloud = cloud_client
        self._segment_duration = segment_duration
        self._session_start = session_start
        self._running = False

    def process_file(self) -> None:
        """Process the entire audio file in segments. Used for post-recording batch."""
        self._db.set_status("audio", "running")
        try:
            segments = self._read_segments()
            total = len(segments)
            for i, (start_time, end_time, audio_bytes) in enumerate(segments):
                text, confidence, source = self._transcribe_segment(audio_bytes)
                self._db.insert_transcript(start_time, end_time, text, confidence, source)
                self._db.set_status("audio", "running", progress=(i + 1) / total)
            self._db.set_status("audio", "done", progress=1.0)
        except Exception as exc:
            logger.error("Audio transcriber failed: {}", exc)
            self._db.set_status("audio", "error", error_msg=str(exc))

    def _read_segments(self) -> list[tuple[float, float, bytes]]:
        """Read the WAV file and split into fixed-duration segments."""
        segments = []
        with wave.open(self._audio_path, "rb") as wf:
            sample_rate = wf.getframerate()
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            total_frames = wf.getnframes()
            frames_per_segment = int(sample_rate * self._segment_duration)

            offset = 0
            while offset < total_frames:
                chunk_frames = min(frames_per_segment, total_frames - offset)
                raw = wf.readframes(chunk_frames)
                start_time = offset / sample_rate
                end_time = (offset + chunk_frames) / sample_rate

                # Wrap raw PCM in a WAV header for the ASR engine
                import io
                buf = io.BytesIO()
                with wave.open(buf, "wb") as seg_wf:
                    seg_wf.setnchannels(n_channels)
                    seg_wf.setsampwidth(sampwidth)
                    seg_wf.setframerate(sample_rate)
                    seg_wf.writeframes(raw)
                segments.append((start_time, end_time, buf.getvalue()))
                offset += chunk_frames

        return segments

    def _transcribe_segment(self, audio_bytes: bytes) -> tuple[str, float, str]:
        """
        Transcribe one audio segment with degradation.

        Returns: (text, confidence, source)
        """
        # Tier 1: Cloud API
        if self._cloud.available:
            try:
                result = self._cloud.transcribe_audio(audio_bytes)
                return result["text"], result.get("confidence", 0.9), "cloud"
            except Exception as exc:
                logger.warning("Cloud ASR failed, trying local: {}", exc)

        # Tier 2: Local whisper
        if _has_local_whisper():
            try:
                result = _transcribe_local(audio_bytes)
                return result["text"], result.get("confidence", 0.8), "local"
            except Exception as exc:
                logger.warning("Local whisper failed: {}", exc)

        # Tier 3: Mark as pending
        return "", 0.0, "pending"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd sidecar && python3 -m pytest tests/test_audio_transcriber.py -v`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add sidecar/analysis/audio_transcriber.py sidecar/tests/test_audio_transcriber.py
git commit -m "feat(phase1): audio transcriber pipeline with cloud/local/pending degradation"
```

---

### Task 4: Frame Extractor Pipeline

**Files:**
- Create: `sidecar/analysis/frame_extractor.py`
- Create: `sidecar/tests/test_frame_extractor.py`

- [ ] **Step 1: Write the failing test**

Create `sidecar/tests/test_frame_extractor.py`:

```python
"""Tests for the video frame extraction pipeline."""

import os
import tempfile

import numpy as np
import pytest
from unittest.mock import MagicMock, patch

from analysis.frame_extractor import FrameExtractor, detect_scene_change
from analysis.storage import ExtractionDB


@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        keyframes_dir = os.path.join(tmpdir, "keyframes")
        os.makedirs(keyframes_dir)
        yield {"db": db, "keyframes_dir": keyframes_dir, "tmpdir": tmpdir}
        db.close()


def test_detect_scene_change_identical_frames():
    """Identical frames should NOT trigger scene change."""
    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    assert detect_scene_change(frame, frame, threshold=0.5) is False


def test_detect_scene_change_different_frames():
    """Completely different frames SHOULD trigger scene change."""
    frame_a = np.zeros((100, 100, 4), dtype=np.uint8)
    frame_b = np.full((100, 100, 4), 255, dtype=np.uint8)
    assert detect_scene_change(frame_a, frame_b, threshold=0.5) is True


def test_frame_extractor_processes_frame(env):
    """Extractor saves keyframe and writes to DB when scene changes."""
    mock_client = MagicMock()
    mock_client.available = True
    mock_client.ocr_image.return_value = "Product: ABC, Price: 99"

    extractor = FrameExtractor(
        db=env["db"],
        keyframes_dir=env["keyframes_dir"],
        cloud_client=mock_client,
        threshold=0.0,  # Every frame triggers
    )

    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    extractor.process_frame(frame, timestamp=5.0)

    rows = env["db"].query_keyframes(0.0, 10.0)
    assert len(rows) == 1
    assert rows[0]["ocr_text"] == "Product: ABC, Price: 99"
    assert os.path.exists(rows[0]["image_path"])


def test_frame_extractor_skips_similar_frame(env):
    """Extractor does NOT save when scene hasn't changed."""
    mock_client = MagicMock()
    mock_client.available = False

    extractor = FrameExtractor(
        db=env["db"],
        keyframes_dir=env["keyframes_dir"],
        cloud_client=mock_client,
        threshold=0.99,  # Almost nothing triggers
    )

    frame = np.full((100, 100, 4), 128, dtype=np.uint8)
    extractor.process_frame(frame, timestamp=1.0)
    extractor.process_frame(frame, timestamp=3.0)

    rows = env["db"].query_keyframes(0.0, 10.0)
    # First frame always saved (no previous), second skipped
    assert len(rows) == 1


def test_frame_extractor_pending_when_no_ocr(env):
    """Without cloud or local OCR, keyframe is saved with source=pending."""
    mock_client = MagicMock()
    mock_client.available = False

    extractor = FrameExtractor(
        db=env["db"],
        keyframes_dir=env["keyframes_dir"],
        cloud_client=mock_client,
        threshold=0.0,
    )

    with patch("analysis.frame_extractor._has_local_ocr", return_value=False):
        frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
        extractor.process_frame(frame, timestamp=2.0)

    rows = env["db"].query_keyframes(0.0, 10.0)
    assert len(rows) == 1
    assert rows[0]["source"] == "pending"
    assert rows[0]["ocr_text"] is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd sidecar && python3 -m pytest tests/test_frame_extractor.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'analysis.frame_extractor'`

- [ ] **Step 3: Write the implementation**

Create `sidecar/analysis/frame_extractor.py`:

```python
"""Video frame extraction pipeline: scene detection + OCR."""

import os
from typing import Optional

import cv2
import numpy as np
from loguru import logger

from analysis.cloud_api import CloudAPIClient
from analysis.storage import ExtractionDB


def _has_local_ocr() -> bool:
    """Check if PaddleOCR or easyocr is installed."""
    try:
        import paddleocr  # noqa: F401
        return True
    except ImportError:
        pass
    try:
        import easyocr  # noqa: F401
        return True
    except ImportError:
        return False


def _ocr_local(image_bgr: np.ndarray) -> str:
    """Run local OCR on a BGR image."""
    try:
        from paddleocr import PaddleOCR
        ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
        results = ocr.ocr(image_bgr, cls=True)
        texts = []
        for line_group in (results or []):
            for item in (line_group or []):
                if item and len(item) >= 2:
                    texts.append(item[1][0])
        return "\n".join(texts)
    except ImportError:
        pass

    try:
        import easyocr
        reader = easyocr.Reader(["ch_sim", "en"], gpu=False)
        results = reader.readtext(image_bgr)
        return "\n".join(item[1] for item in results)
    except ImportError:
        return ""


def detect_scene_change(
    frame_a: np.ndarray, frame_b: np.ndarray, threshold: float = 0.5
) -> bool:
    """
    Compare two BGRA frames using histogram correlation.

    Returns True if the scene has changed (correlation below threshold).
    """
    # Convert BGRA to grayscale for comparison
    gray_a = cv2.cvtColor(frame_a, cv2.COLOR_BGRA2GRAY)
    gray_b = cv2.cvtColor(frame_b, cv2.COLOR_BGRA2GRAY)

    hist_a = cv2.calcHist([gray_a], [0], None, [256], [0, 256])
    hist_b = cv2.calcHist([gray_b], [0], None, [256], [0, 256])

    cv2.normalize(hist_a, hist_a)
    cv2.normalize(hist_b, hist_b)

    correlation = cv2.compareHist(hist_a, hist_b, cv2.HISTCMP_CORREL)
    return correlation < threshold


class FrameExtractor:
    """
    Processes video frames, detects scene changes, saves keyframes, runs OCR.

    Called per-frame from the capture loop. Maintains state for scene comparison.
    """

    def __init__(
        self,
        db: ExtractionDB,
        keyframes_dir: str,
        cloud_client: CloudAPIClient,
        threshold: float = 0.5,
    ) -> None:
        self._db = db
        self._keyframes_dir = keyframes_dir
        self._cloud = cloud_client
        self._threshold = threshold
        self._prev_frame: Optional[np.ndarray] = None
        self._frame_count = 0

    def process_frame(self, frame: np.ndarray, timestamp: float) -> None:
        """
        Process a single BGRA frame. Save as keyframe if scene changed.

        Args:
            frame: BGRA numpy array (height, width, 4)
            timestamp: seconds since recording start
        """
        is_first = self._prev_frame is None
        changed = is_first or detect_scene_change(self._prev_frame, frame, self._threshold)
        self._prev_frame = frame.copy()

        if not changed:
            return

        self._frame_count += 1

        # Save keyframe image
        image_path = os.path.join(self._keyframes_dir, f"frame_{self._frame_count:04d}.png")
        # Convert BGRA to BGR for cv2.imwrite
        bgr = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        cv2.imwrite(image_path, bgr)

        # OCR with degradation
        ocr_text, source = self._run_ocr(bgr, image_path)

        # Compute scene score (how different from previous)
        scene_score = 1.0 if is_first else self._compute_score(frame)

        self._db.insert_keyframe(
            timestamp=timestamp,
            image_path=image_path,
            ocr_text=ocr_text,
            scene_score=scene_score,
            source=source,
        )

    def _run_ocr(self, image_bgr: np.ndarray, image_path: str) -> tuple[Optional[str], str]:
        """Run OCR with degradation: cloud → local → pending."""
        # Tier 1: Cloud
        if self._cloud.available:
            try:
                _, buf = cv2.imencode(".png", image_bgr)
                text = self._cloud.ocr_image(buf.tobytes())
                return text, "cloud"
            except Exception as exc:
                logger.warning("Cloud OCR failed: {}", exc)

        # Tier 2: Local
        if _has_local_ocr():
            try:
                text = _ocr_local(image_bgr)
                return text, "local"
            except Exception as exc:
                logger.warning("Local OCR failed: {}", exc)

        # Tier 3: Pending
        return None, "pending"

    def _compute_score(self, frame: np.ndarray) -> float:
        """Compute scene change score (0=identical, 1=completely different)."""
        if self._prev_frame is None:
            return 1.0
        gray_a = cv2.cvtColor(self._prev_frame, cv2.COLOR_BGRA2GRAY)
        gray_b = cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY)
        hist_a = cv2.calcHist([gray_a], [0], None, [256], [0, 256])
        hist_b = cv2.calcHist([gray_b], [0], None, [256], [0, 256])
        cv2.normalize(hist_a, hist_a)
        cv2.normalize(hist_b, hist_b)
        corr = cv2.compareHist(hist_a, hist_b, cv2.HISTCMP_CORREL)
        return max(0.0, 1.0 - corr)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd sidecar && pip3 install opencv-python-headless && python3 -m pytest tests/test_frame_extractor.py -v`
Expected: All 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add sidecar/analysis/frame_extractor.py sidecar/tests/test_frame_extractor.py
git commit -m "feat(phase1): frame extractor with scene change detection and OCR degradation"
```

---

### Task 5: Danmaku Extractor Pipeline

**Files:**
- Create: `sidecar/analysis/danmaku_extractor.py`
- Create: `sidecar/tests/test_danmaku_extractor.py`

- [ ] **Step 1: Write the failing test**

Create `sidecar/tests/test_danmaku_extractor.py`:

```python
"""Tests for the danmaku/comment extraction pipeline."""

import os
import tempfile

import numpy as np
import pytest
from unittest.mock import MagicMock, patch

from analysis.danmaku_extractor import DanmakuExtractor, text_similarity
from analysis.storage import ExtractionDB


@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        yield {"db": db, "tmpdir": tmpdir}
        db.close()


def test_text_similarity_identical():
    assert text_similarity("hello world", "hello world") == 1.0


def test_text_similarity_different():
    assert text_similarity("hello", "world") < 0.5


def test_text_similarity_empty():
    assert text_similarity("", "") == 1.0
    assert text_similarity("hello", "") == 0.0


def test_danmaku_extractor_extracts_text(env):
    """Extractor crops region, runs OCR, writes to DB."""
    mock_client = MagicMock()
    mock_client.available = True
    mock_client.ocr_image.return_value = "user1: great product!\nuser2: how much?"

    region = {"left": 10, "top": 10, "width": 50, "height": 80}
    extractor = DanmakuExtractor(
        db=env["db"],
        cloud_client=mock_client,
        danmaku_region=region,
    )

    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    extractor.process_frame(frame, timestamp=5.0)

    rows = env["db"].query_danmaku(0.0, 10.0)
    assert len(rows) == 1
    assert "great product" in rows[0]["text"]


def test_danmaku_extractor_deduplicates(env):
    """Same text in consecutive frames is not inserted twice."""
    mock_client = MagicMock()
    mock_client.available = True
    mock_client.ocr_image.return_value = "same comment"

    region = {"left": 0, "top": 0, "width": 100, "height": 100}
    extractor = DanmakuExtractor(
        db=env["db"],
        cloud_client=mock_client,
        danmaku_region=region,
    )

    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    extractor.process_frame(frame, timestamp=1.0)
    extractor.process_frame(frame, timestamp=3.0)

    rows = env["db"].query_danmaku(0.0, 10.0)
    assert len(rows) == 1  # Deduplicated


def test_danmaku_extractor_no_region_skips(env):
    """If no danmaku region is set, process_frame does nothing."""
    mock_client = MagicMock()
    extractor = DanmakuExtractor(
        db=env["db"],
        cloud_client=mock_client,
        danmaku_region=None,
    )

    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    extractor.process_frame(frame, timestamp=1.0)

    rows = env["db"].query_danmaku(0.0, 10.0)
    assert len(rows) == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd sidecar && python3 -m pytest tests/test_danmaku_extractor.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'analysis.danmaku_extractor'`

- [ ] **Step 3: Write the implementation**

Create `sidecar/analysis/danmaku_extractor.py`:

```python
"""Danmaku/comment extraction pipeline: crop region, OCR, deduplicate."""

from typing import Optional

import cv2
import numpy as np
from loguru import logger

from analysis.cloud_api import CloudAPIClient
from analysis.frame_extractor import _has_local_ocr, _ocr_local
from analysis.storage import ExtractionDB


def text_similarity(a: str, b: str) -> float:
    """
    Compute similarity between two strings using character-level overlap.

    Returns 0.0 (completely different) to 1.0 (identical).
    """
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    set_a = set(a)
    set_b = set(b)
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union)


class DanmakuExtractor:
    """
    Extracts danmaku/comment text from a cropped sub-region of each frame.

    Deduplicates consecutive OCR results to avoid storing repeated text.
    """

    def __init__(
        self,
        db: ExtractionDB,
        cloud_client: CloudAPIClient,
        danmaku_region: Optional[dict],
        similarity_threshold: float = 0.8,
    ) -> None:
        self._db = db
        self._cloud = cloud_client
        self._region = danmaku_region
        self._threshold = similarity_threshold
        self._prev_text: str = ""

    def process_frame(self, frame: np.ndarray, timestamp: float) -> None:
        """
        Crop the danmaku region from frame, OCR it, deduplicate, store.

        Args:
            frame: Full BGRA frame (height, width, 4)
            timestamp: seconds since recording start
        """
        if self._region is None:
            return

        # Crop the danmaku sub-region
        left = self._region["left"]
        top = self._region["top"]
        width = self._region["width"]
        height = self._region["height"]

        h, w = frame.shape[:2]
        # Clamp to frame bounds
        x1 = max(0, min(left, w))
        y1 = max(0, min(top, h))
        x2 = max(0, min(left + width, w))
        y2 = max(0, min(top + height, h))

        if x2 <= x1 or y2 <= y1:
            return

        cropped = frame[y1:y2, x1:x2]

        # OCR the cropped region
        text, source = self._run_ocr(cropped)
        if not text:
            return

        # Deduplicate
        similarity = text_similarity(text, self._prev_text)
        if similarity >= self._threshold:
            return

        self._prev_text = text
        self._db.insert_danmaku(timestamp=timestamp, text=text, source=source)

    def _run_ocr(self, cropped_bgra: np.ndarray) -> tuple[str, str]:
        """Run OCR with degradation: cloud → local → skip."""
        bgr = cv2.cvtColor(cropped_bgra, cv2.COLOR_BGRA2BGR)

        # Tier 1: Cloud
        if self._cloud.available:
            try:
                _, buf = cv2.imencode(".png", bgr)
                text = self._cloud.ocr_image(buf.tobytes())
                return text, "cloud"
            except Exception as exc:
                logger.warning("Cloud OCR failed for danmaku: {}", exc)

        # Tier 2: Local
        if _has_local_ocr():
            try:
                text = _ocr_local(bgr)
                return text, "local"
            except Exception as exc:
                logger.warning("Local OCR failed for danmaku: {}", exc)

        return "", "pending"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd sidecar && python3 -m pytest tests/test_danmaku_extractor.py -v`
Expected: All 6 tests PASS

- [ ] **Step 5: Commit**

```bash
git add sidecar/analysis/danmaku_extractor.py sidecar/tests/test_danmaku_extractor.py
git commit -m "feat(phase1): danmaku extractor with region crop, OCR, and deduplication"
```

---

### Task 6: Pipeline Orchestrator

**Files:**
- Create: `sidecar/analysis/orchestrator.py`
- Create: `sidecar/tests/test_orchestrator.py`

- [ ] **Step 1: Write the failing test**

Create `sidecar/tests/test_orchestrator.py`:

```python
"""Tests for the pipeline orchestrator."""

import os
import tempfile
import time

import numpy as np
import pytest
from unittest.mock import MagicMock, patch

from analysis.orchestrator import PipelineOrchestrator
from analysis.storage import ExtractionDB


@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        session_dir = tmpdir
        os.makedirs(os.path.join(session_dir, "keyframes"), exist_ok=True)
        audio_path = os.path.join(session_dir, "audio.wav")
        # Create a minimal WAV file
        import wave, struct
        with wave.open(audio_path, "w") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(struct.pack("<16000h", *([0] * 16000)))  # 1 second
        yield {"session_dir": session_dir, "audio_path": audio_path}


def test_orchestrator_start_creates_db(env):
    config = {
        "enable_analysis": True,
        "api_provider": "",
        "api_key": "",
        "danmaku_region": None,
    }
    orch = PipelineOrchestrator()
    orch.start(env["session_dir"], env["audio_path"], config, session_start=time.monotonic())

    db_path = os.path.join(env["session_dir"], "session.db")
    assert os.path.exists(db_path)

    orch.stop()


def test_orchestrator_stop_sets_done_status(env):
    config = {
        "enable_analysis": True,
        "api_provider": "",
        "api_key": "",
        "danmaku_region": None,
    }
    orch = PipelineOrchestrator()
    orch.start(env["session_dir"], env["audio_path"], config, session_start=time.monotonic())

    # Feed a frame so the video pipeline has something to do
    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    orch.on_frame(frame, 0.5)

    orch.stop()

    db = orch.db
    assert db is not None
    statuses = db.get_all_statuses()
    # All pipelines should have a terminal status
    for s in statuses:
        assert s["status"] in ("done", "error", "pending")


def test_orchestrator_disabled_does_nothing(env):
    config = {
        "enable_analysis": False,
        "api_provider": "",
        "api_key": "",
        "danmaku_region": None,
    }
    orch = PipelineOrchestrator()
    orch.start(env["session_dir"], env["audio_path"], config, session_start=time.monotonic())

    db_path = os.path.join(env["session_dir"], "session.db")
    assert not os.path.exists(db_path)

    orch.stop()


def test_orchestrator_on_frame_dispatches(env):
    config = {
        "enable_analysis": True,
        "api_provider": "",
        "api_key": "",
        "danmaku_region": {"left": 0, "top": 0, "width": 50, "height": 50},
    }
    orch = PipelineOrchestrator()
    orch.start(env["session_dir"], env["audio_path"], config, session_start=time.monotonic())

    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    # Should not raise
    orch.on_frame(frame, 1.0)
    orch.on_frame(frame, 3.0)

    orch.stop()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd sidecar && python3 -m pytest tests/test_orchestrator.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'analysis.orchestrator'`

- [ ] **Step 3: Write the implementation**

Create `sidecar/analysis/orchestrator.py`:

```python
"""Pipeline orchestrator: manages extraction pipeline lifecycle and degradation."""

import os
import threading
import time
from typing import Optional

import numpy as np
from loguru import logger

from analysis.audio_transcriber import AudioTranscriber
from analysis.cloud_api import CloudAPIClient
from analysis.danmaku_extractor import DanmakuExtractor
from analysis.frame_extractor import FrameExtractor
from analysis.storage import ExtractionDB


class PipelineOrchestrator:
    """
    Coordinates the three extraction pipelines (audio, video, danmaku).

    Usage:
        orch = PipelineOrchestrator()
        orch.start(session_dir, audio_path, config, session_start)
        # During recording:
        orch.on_frame(frame, timestamp)
        # When stopping:
        orch.stop()
    """

    def __init__(self) -> None:
        self._db: Optional[ExtractionDB] = None
        self._cloud: Optional[CloudAPIClient] = None
        self._frame_extractor: Optional[FrameExtractor] = None
        self._danmaku_extractor: Optional[DanmakuExtractor] = None
        self._audio_transcriber: Optional[AudioTranscriber] = None
        self._audio_thread: Optional[threading.Thread] = None
        self._enabled = False
        self._frame_interval = 2.0  # Process 1 frame every 2 seconds
        self._last_frame_time = 0.0

    @property
    def db(self) -> Optional[ExtractionDB]:
        return self._db

    def start(
        self,
        session_dir: str,
        audio_path: str,
        config: dict,
        session_start: float,
    ) -> None:
        """
        Initialize and start all extraction pipelines.

        Args:
            session_dir: Path to the session directory
            audio_path: Path to the audio WAV file
            config: Dict with enable_analysis, api_provider, api_key, danmaku_region
            session_start: monotonic clock anchor
        """
        if not config.get("enable_analysis", False):
            self._enabled = False
            return

        self._enabled = True
        db_path = os.path.join(session_dir, "session.db")
        self._db = ExtractionDB(db_path)

        # Initialize cloud client
        provider = config.get("api_provider", "")
        api_key = config.get("api_key", "")
        self._cloud = CloudAPIClient(provider=provider, api_key=api_key)
        if provider and api_key:
            self._cloud.probe_availability()
            if self._cloud.available:
                logger.info("Cloud API ({}) is available", provider)
            else:
                logger.warning("Cloud API ({}) is not available, will use local/pending", provider)

        # Initialize frame extractor
        keyframes_dir = os.path.join(session_dir, "keyframes")
        os.makedirs(keyframes_dir, exist_ok=True)
        self._frame_extractor = FrameExtractor(
            db=self._db,
            keyframes_dir=keyframes_dir,
            cloud_client=self._cloud,
        )
        self._db.set_status("video", "running")

        # Initialize danmaku extractor
        danmaku_region = config.get("danmaku_region")
        self._danmaku_extractor = DanmakuExtractor(
            db=self._db,
            cloud_client=self._cloud,
            danmaku_region=danmaku_region,
        )
        if danmaku_region:
            self._db.set_status("danmaku", "running")

        # Initialize audio transcriber (runs in background thread after stop)
        self._audio_transcriber = AudioTranscriber(
            audio_path=audio_path,
            db=self._db,
            cloud_client=self._cloud,
            segment_duration=30.0,
            session_start=session_start,
        )

        logger.info("Extraction pipelines started (cloud={}, danmaku={})",
                     self._cloud.available, danmaku_region is not None)

    def on_frame(self, frame: np.ndarray, timestamp: float) -> None:
        """
        Called per captured frame. Dispatches to video and danmaku pipelines.

        Rate-limited to one processing call per _frame_interval seconds.
        """
        if not self._enabled:
            return

        if timestamp - self._last_frame_time < self._frame_interval:
            return
        self._last_frame_time = timestamp

        # Frame extractor
        if self._frame_extractor is not None:
            try:
                self._frame_extractor.process_frame(frame, timestamp)
            except Exception as exc:
                logger.error("Frame extractor error: {}", exc)
                if self._db:
                    self._db.set_status("video", "error", error_msg=str(exc))

        # Danmaku extractor
        if self._danmaku_extractor is not None:
            try:
                self._danmaku_extractor.process_frame(frame, timestamp)
            except Exception as exc:
                logger.error("Danmaku extractor error: {}", exc)
                if self._db:
                    self._db.set_status("danmaku", "error", error_msg=str(exc))

    def stop(self) -> None:
        """Stop all pipelines and trigger post-recording audio processing."""
        if not self._enabled:
            return

        # Mark video/danmaku as done
        if self._db:
            video_status = self._db.get_status("video")
            if video_status and video_status["status"] == "running":
                self._db.set_status("video", "done", progress=1.0)

            danmaku_status = self._db.get_status("danmaku")
            if danmaku_status and danmaku_status["status"] == "running":
                self._db.set_status("danmaku", "done", progress=1.0)

        # Process audio in background thread (post-recording)
        if self._audio_transcriber is not None:
            self._audio_thread = threading.Thread(
                target=self._run_audio_processing,
                daemon=True,
                name="AudioTranscriberPost",
            )
            self._audio_thread.start()

        # Clean up cloud client
        if self._cloud:
            self._cloud.close()

        logger.info("Extraction pipelines stopped")

    def _run_audio_processing(self) -> None:
        """Run audio transcription in background after recording stops."""
        try:
            if self._audio_transcriber:
                self._audio_transcriber.process_file()
        except Exception as exc:
            logger.error("Post-recording audio processing failed: {}", exc)
            if self._db:
                self._db.set_status("audio", "error", error_msg=str(exc))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd sidecar && python3 -m pytest tests/test_orchestrator.py -v`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add sidecar/analysis/orchestrator.py sidecar/tests/test_orchestrator.py
git commit -m "feat(phase1): pipeline orchestrator with lifecycle management and degradation"
```

---

### Task 7: Wire Orchestrator into SessionManager + API

**Files:**
- Modify: `sidecar/models/session.py`
- Modify: `sidecar/capture/session_manager.py`
- Modify: `sidecar/api/session.py`

- [ ] **Step 1: Extend SessionConfig model**

In `sidecar/models/session.py`, add analysis fields to `SessionConfig`:

```python
class SessionConfig(BaseModel):
    """Configuration provided by the user when starting a session."""

    region: dict  # Expected keys: left, top, width, height
    fps: int
    alias: str = ""
    enable_analysis: bool = False
    danmaku_region: Optional[dict] = None  # {left, top, width, height} relative to capture region
    api_provider: str = ""
    api_key: str = ""
```

- [ ] **Step 2: Wire orchestrator into SessionManager.start_session()**

In `sidecar/capture/session_manager.py`, add orchestrator import and initialization:

Add import at top:
```python
from analysis.orchestrator import PipelineOrchestrator
```

Add `orchestrator` field to `_SessionRecord`:
```python
orchestrator: Optional[PipelineOrchestrator] = None
```

In `start_session()`, after `capture_loop.start(on_frame, on_error=on_capture_error)`, add:

```python
        # Start extraction pipelines if analysis is enabled
        orchestrator = PipelineOrchestrator()
        orchestrator.start(
            session_dir=session_dir_str,
            audio_path=audio_path,
            config={
                "enable_analysis": config.enable_analysis,
                "api_provider": config.api_provider,
                "api_key": config.api_key,
                "danmaku_region": config.danmaku_region,
            },
            session_start=session_start,
        )
```

Update the `on_frame` callback to also dispatch to the orchestrator:
```python
        def on_frame(frame, timestamp):  # noqa: ANN001
            writer.write_frame(frame)
            orchestrator.on_frame(frame, timestamp)
```

Add `orchestrator=orchestrator` to the `_SessionRecord` constructor.

- [ ] **Step 3: Wire orchestrator into SessionManager.stop_session()**

In `stop_session()`, after stopping capture_loop, audio, and writer, add:

```python
        if updated.orchestrator is not None:
            updated.orchestrator.stop()
```

- [ ] **Step 4: Add extractions query endpoint**

In `sidecar/api/session.py`, add a new endpoint:

```python
from analysis.storage import ExtractionDB

@router.get("/{session_id}/extractions")
async def get_extractions(
    session_id: str,
    type: str = "all",
    from_time: float = 0.0,
    to_time: float = 999999.0,
) -> dict:
    """Query extraction results for a session."""
    record = _session_manager._get_record(session_id)
    db_path = os.path.join(record.session_dir, "session.db")
    if not os.path.exists(db_path):
        return {"transcripts": [], "keyframes": [], "danmaku": [], "status": []}

    db = ExtractionDB(db_path)
    try:
        result = {}
        if type in ("all", "transcripts"):
            result["transcripts"] = db.query_transcripts(from_time, to_time)
        if type in ("all", "keyframes"):
            result["keyframes"] = db.query_keyframes(from_time, to_time)
        if type in ("all", "danmaku"):
            result["danmaku"] = db.query_danmaku(from_time, to_time)
        result["status"] = db.get_all_statuses()
        return result
    finally:
        db.close()
```

Add `import os` at top if not already present.

- [ ] **Step 5: Run all existing tests to verify nothing is broken**

Run: `cd sidecar && python3 -m pytest tests/ -v`
Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add sidecar/models/session.py sidecar/capture/session_manager.py sidecar/api/session.py
git commit -m "feat(phase1): wire orchestrator into session lifecycle and add extractions API"
```

---

### Task 8: Frontend — Analysis Toggle UI

**Files:**
- Modify: `src/stores/sessionStore.ts`
- Modify: `src/lib/api.ts`
- Modify: `src/components/StreamPanel/CaptureControls.tsx`

- [ ] **Step 1: Add analysis fields to Zustand store**

In `src/stores/sessionStore.ts`, add to `SessionStore` interface:

```typescript
  enableAnalysis: boolean
  apiProvider: string
  apiKey: string
  danmakuRegion: RegionCoords | null
  setEnableAnalysis: (v: boolean) => void
  setApiProvider: (v: string) => void
  setApiKey: (v: string) => void
  setDanmakuRegion: (r: RegionCoords | null) => void
```

And add to the store initial state and setters:

```typescript
  enableAnalysis: false,
  apiProvider: '',
  apiKey: '',
  danmakuRegion: null,
  setEnableAnalysis: (enableAnalysis) => set((state) => ({ ...state, enableAnalysis })),
  setApiProvider: (apiProvider) => set((state) => ({ ...state, apiProvider })),
  setApiKey: (apiKey) => set((state) => ({ ...state, apiKey })),
  setDanmakuRegion: (danmakuRegion) => set((state) => ({ ...state, danmakuRegion })),
```

- [ ] **Step 2: Update startSession API to include analysis config**

In `src/lib/api.ts`, update `StartSessionConfig`:

```typescript
interface StartSessionConfig {
  region: RegionCoords
  fps: number
  alias?: string
  enable_analysis?: boolean
  danmaku_region?: { left: number; top: number; width: number; height: number } | null
  api_provider?: string
  api_key?: string
}
```

Update the `body` in `startSession()` to include the new fields:

```typescript
  const body = {
    region: {
      left: config.region.x,
      top: config.region.y,
      width: config.region.width,
      height: config.region.height,
    },
    fps: config.fps,
    ...(config.alias ? { alias: config.alias } : {}),
    enable_analysis: config.enable_analysis ?? false,
    ...(config.danmaku_region ? { danmaku_region: config.danmaku_region } : {}),
    ...(config.api_provider ? { api_provider: config.api_provider } : {}),
    ...(config.api_key ? { api_key: config.api_key } : {}),
  }
```

- [ ] **Step 3: Add analysis toggle UI to CaptureControls**

In `src/components/StreamPanel/CaptureControls.tsx`, add analysis controls after the alias input and before the start/stop buttons:

```tsx
      {/* Analysis toggle — only when not recording */}
      {!isRecording && (
        <div className="flex flex-col gap-2">
          <label className="flex items-center gap-2 text-sm text-gray-300">
            <input
              type="checkbox"
              checked={enableAnalysis}
              onChange={(e) => setEnableAnalysis(e.target.checked)}
              className="rounded border-gray-600 bg-gray-700"
            />
            启用内容分析
          </label>

          {enableAnalysis && (
            <>
              <select
                value={apiProvider}
                onChange={(e) => setApiProvider(e.target.value)}
                className="px-2 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600"
              >
                <option value="">选择 AI 提供商</option>
                <option value="doubao">豆包 (Doubao)</option>
                <option value="qwen">通义千问 (Qwen)</option>
                <option value="openai">OpenAI</option>
              </select>

              {apiProvider && (
                <input
                  type="password"
                  placeholder="API Key"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  className="px-3 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 placeholder-gray-500 focus:outline-none focus:border-blue-500"
                />
              )}
            </>
          )}
        </div>
      )}
```

Destructure the new store fields at the top of the component:

```typescript
  const { region, sessionId, fps, alias, enableAnalysis, apiProvider, apiKey, danmakuRegion,
          setRegion, setSessionId, setFps, setAlias, setEnableAnalysis, setApiProvider, setApiKey } =
    useSessionStore()
```

Update `handleStart` to pass analysis config:

```typescript
      const response = await startSession({
        region,
        fps,
        alias: alias || undefined,
        enable_analysis: enableAnalysis,
        api_provider: apiProvider || undefined,
        api_key: apiKey || undefined,
        danmaku_region: danmakuRegion ? {
          left: danmakuRegion.x,
          top: danmakuRegion.y,
          width: danmakuRegion.width,
          height: danmakuRegion.height,
        } : undefined,
      })
```

- [ ] **Step 4: Verify TypeScript compiles**

Run: `npx tsc --noEmit`
Expected: No errors

- [ ] **Step 5: Run frontend tests**

Run: `npx vitest run`
Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add src/stores/sessionStore.ts src/lib/api.ts src/components/StreamPanel/CaptureControls.tsx
git commit -m "feat(phase1): frontend analysis toggle with API provider config"
```

---

### Task 9: Rebuild Sidecar + Integration Test

**Files:**
- Modify: `sidecar/sidecar-aarch64-apple-darwin.spec` (may need hidden imports)
- Binary: `src-tauri/binaries/sidecar-aarch64-apple-darwin`

- [ ] **Step 1: Install new Python dependencies**

```bash
cd sidecar && pip3 install opencv-python-headless httpx
```

- [ ] **Step 2: Run all Python tests**

```bash
cd sidecar && python3 -m pytest tests/ -v
```

Expected: All tests PASS

- [ ] **Step 3: Run all frontend tests**

```bash
npx vitest run
```

Expected: All tests PASS

- [ ] **Step 4: Update PyInstaller spec if needed**

If PyInstaller fails to bundle `analysis` package, add hidden imports to `sidecar-aarch64-apple-darwin.spec`:

```python
hiddenimports=['analysis', 'analysis.storage', 'analysis.cloud_api',
               'analysis.audio_transcriber', 'analysis.frame_extractor',
               'analysis.danmaku_extractor', 'analysis.orchestrator'],
```

- [ ] **Step 5: Rebuild sidecar binary**

```bash
cd sidecar && python3 -m PyInstaller sidecar-aarch64-apple-darwin.spec --clean --noconfirm
cp dist/sidecar-aarch64-apple-darwin ../src-tauri/binaries/
```

- [ ] **Step 6: Smoke test — start app, enable analysis, verify no crash**

```bash
cd /Users/ricelin/Projects/livestream-recorder && pnpm tauri dev
```

Manual test:
1. Select region
2. Toggle "启用内容分析" ON
3. Select an API provider (or leave empty for pending mode)
4. Start recording for 30 seconds
5. Stop recording
6. Check `~/Library/Application Support/LivestreamRecorder/sessions/` — latest session should have `session.db` and `keyframes/` directory

- [ ] **Step 7: Commit**

```bash
git add sidecar/ src-tauri/binaries/sidecar-aarch64-apple-darwin
git commit -m "feat(phase1): rebuild sidecar with content extraction pipelines"
```

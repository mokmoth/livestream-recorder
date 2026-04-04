# Phase 2: Content Analysis Layer — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build AI-powered content analysis that processes Phase 1 extraction data (transcripts + OCR) into structured insights, generates Markdown reports, and supports user-customizable prompt templates.

**Architecture:** A ContentAnalyzer reads transcripts and keyframes from session.db, splits into time-windowed segments, sends each to the existing OpenAI-compatible API with content-type-aware prompts, stores structured results back into session.db, and generates a Markdown report file. Analysis is triggered automatically after ASR completes (configurable) or manually via API. Frontend adds content-type selection, prompt template editing, and analysis status/actions to recording history.

**Tech Stack:** Python 3, sqlite3, httpx (existing CloudAPIClient), React 19, Zustand, TanStack Query

---

## File Map

| File | Action | Responsibility |
|------|--------|---------------|
| `sidecar/analysis/storage.py` | Modify | Add analysis_segments + analysis_meta tables and methods |
| `sidecar/analysis/prompt_templates.py` | Create | Built-in prompt templates and template selection logic |
| `sidecar/analysis/content_analyzer.py` | Create | Segmented analysis engine: merge data, call AI, parse results |
| `sidecar/analysis/report_generator.py` | Create | Generate Markdown report from analysis results |
| `sidecar/analysis/orchestrator.py` | Modify | Auto-trigger analysis after ASR completes |
| `sidecar/models/session.py` | Modify | Add content_type, custom_prompt, auto_analyze to SessionConfig; add analysis fields to RecordingEntry |
| `sidecar/capture/session_manager.py` | Modify | Pass new config fields to orchestrator |
| `sidecar/api/session.py` | Modify | Add /analyze and /analysis endpoints |
| `sidecar/storage/file_store.py` | Modify | Include analysis status and report path in RecordingEntry |
| `sidecar/tests/test_content_analyzer.py` | Create | Analysis engine tests |
| `sidecar/tests/test_report_generator.py` | Create | Report generation tests |
| `src/stores/sessionStore.ts` | Modify | Add analysis config fields + prompt template store |
| `src/lib/api.ts` | Modify | Add analyze trigger + analysis query + prompt template types |
| `src/components/StreamPanel/CaptureControls.tsx` | Modify | Add content type, custom prompt, template editor, auto-analyze toggle |
| `src/components/RecordingHistory/RecordingHistory.tsx` | Modify | Add analysis status, analyze button, report button |

---

### Task 1: Extend Storage Layer with Analysis Tables

**Files:**
- Modify: `sidecar/analysis/storage.py`
- Create: `sidecar/tests/test_content_analyzer.py` (storage part)

- [ ] **Step 1: Write failing tests for analysis storage**

Create `sidecar/tests/test_analysis_storage.py`:

```python
"""Tests for analysis storage extensions."""

import os
import json
import tempfile

import pytest

from analysis.storage import ExtractionDB


@pytest.fixture
def db():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "session.db")
        database = ExtractionDB(db_path)
        yield database
        database.close()


def test_analysis_tables_created(db: ExtractionDB):
    tables = db.list_tables()
    assert "analysis_segments" in tables
    assert "analysis_meta" in tables


def test_insert_and_query_analysis_segment(db: ExtractionDB):
    key_info = json.dumps([{"type": "product", "content": "牛仔裤 ¥69", "timestamp": 15.0}])
    events = json.dumps([{"event": "价格公布", "timestamp": 15.0, "description": "主播公布特价"}])
    db.insert_analysis_segment(
        start_time=0.0, end_time=300.0, summary="主播推销牛仔裤",
        key_info=key_info, events=events, content_type="ecommerce",
    )
    rows = db.query_analysis_segments(0.0, 300.0)
    assert len(rows) == 1
    assert rows[0]["summary"] == "主播推销牛仔裤"
    assert json.loads(rows[0]["key_info"])[0]["content"] == "牛仔裤 ¥69"


def test_analysis_meta_lifecycle(db: ExtractionDB):
    db.set_analysis_meta(content_type="ecommerce", full_summary=None, prompt_template="test", status="running")
    meta = db.get_analysis_meta()
    assert meta is not None
    assert meta["status"] == "running"

    db.set_analysis_meta(content_type="ecommerce", full_summary="总结内容", prompt_template="test", status="done")
    meta = db.get_analysis_meta()
    assert meta["status"] == "done"
    assert meta["full_summary"] == "总结内容"


def test_clear_analysis_segments(db: ExtractionDB):
    db.insert_analysis_segment(0.0, 60.0, "s1", "[]", "[]", "auto")
    db.insert_analysis_segment(60.0, 120.0, "s2", "[]", "[]", "auto")
    assert len(db.query_analysis_segments(0.0, 999.0)) == 2
    db.clear_analysis()
    assert len(db.query_analysis_segments(0.0, 999.0)) == 0
    assert db.get_analysis_meta() is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd sidecar && python3 -m pytest tests/test_analysis_storage.py -v`
Expected: FAIL — methods not found

- [ ] **Step 3: Implement analysis storage methods**

Add to `sidecar/analysis/storage.py` in `_create_tables()`, append these CREATE TABLE statements to the existing executescript:

```sql
CREATE TABLE IF NOT EXISTS analysis_segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time REAL NOT NULL,
    end_time REAL NOT NULL,
    summary TEXT NOT NULL,
    key_info TEXT NOT NULL,
    events TEXT NOT NULL,
    content_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'done'
);

CREATE TABLE IF NOT EXISTS analysis_meta (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_type TEXT NOT NULL,
    full_summary TEXT,
    prompt_template TEXT,
    analyzed_at TEXT,
    status TEXT NOT NULL
);
```

Add these methods to ExtractionDB class:

```python
    # -- Analysis Segments --

    def insert_analysis_segment(
        self, start_time: float, end_time: float, summary: str,
        key_info: str, events: str, content_type: str, status: str = "done",
    ) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO analysis_segments (start_time, end_time, summary, key_info, events, content_type, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (start_time, end_time, summary, key_info, events, content_type, status),
            )
            self._conn.commit()

    def query_analysis_segments(self, from_time: float, to_time: float) -> list[dict]:
        cursor = self._conn.execute(
            "SELECT * FROM analysis_segments WHERE start_time >= ? AND end_time <= ? ORDER BY start_time",
            (from_time, to_time),
        )
        return [dict(row) for row in cursor.fetchall()]

    def clear_analysis(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM analysis_segments")
            self._conn.execute("DELETE FROM analysis_meta")
            self._conn.commit()

    # -- Analysis Meta --

    def set_analysis_meta(
        self, content_type: str, full_summary: Optional[str],
        prompt_template: str, status: str,
    ) -> None:
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute("DELETE FROM analysis_meta")
            self._conn.execute(
                "INSERT INTO analysis_meta (content_type, full_summary, prompt_template, analyzed_at, status) VALUES (?, ?, ?, ?, ?)",
                (content_type, full_summary, prompt_template, now, status),
            )
            self._conn.commit()

    def get_analysis_meta(self) -> Optional[dict]:
        cursor = self._conn.execute("SELECT * FROM analysis_meta LIMIT 1")
        row = cursor.fetchone()
        return dict(row) if row else None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd sidecar && python3 -m pytest tests/test_analysis_storage.py -v`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add sidecar/analysis/storage.py sidecar/tests/test_analysis_storage.py
git commit -m "feat(phase2): analysis storage tables and methods"
```

---

### Task 2: Prompt Templates Module

**Files:**
- Create: `sidecar/analysis/prompt_templates.py`

- [ ] **Step 1: Create prompt templates module**

Create `sidecar/analysis/prompt_templates.py`:

```python
"""Built-in prompt templates for content analysis."""

ECOMMERCE_TEMPLATE = """你是一个电商直播内容分析专家。请分析以下直播片段，重点提取：
- 商品名称和描述
- 价格信息（原价、促销价、优惠幅度）
- 卖点和推荐理由
- 促销活动和限时优惠
- 商品对比信息

请用JSON格式返回分析结果。"""

EDUCATION_TEMPLATE = """你是一个知识类内容分析专家。请分析以下直播/讲座片段，重点提取：
- 核心知识点和概念
- 主要论点和论据
- 引用的数据、案例或参考资料
- 问答互动内容
- 总结和要点归纳

请用JSON格式返回分析结果。"""

GENERAL_TEMPLATE = """你是一个直播内容分析专家。请分析以下直播片段，提取所有有价值的信息，包括：
- 关键内容摘要
- 重要信息点（人物、事件、数据、观点等）
- 值得关注的时间节点和事件

请用JSON格式返回分析结果。"""

CLASSIFICATION_PROMPT = """请根据以下直播内容片段，判断这是哪种类型的直播。
只返回以下类型之一：ecommerce（电商直播）、education（知识教育）、other（其他）。
只返回类型标签，不要其他内容。"""

SEGMENT_ANALYSIS_PROMPT = """分析以下直播内容片段。

时间范围: {start_time} - {end_time}

语音转写内容:
{transcript_text}

画面文字(OCR):
{ocr_text}

{custom_prompt}

请用以下JSON格式返回分析结果（不要包含其他内容，只返回JSON）:
{{
  "summary": "段落摘要文本",
  "key_info": [{{"type": "product|price|knowledge|event|other", "content": "具体内容", "timestamp": 时间秒数}}],
  "events": [{{"event": "事件名称", "timestamp": 时间秒数, "description": "描述"}}]
}}"""

FULL_SUMMARY_PROMPT = """以下是一个直播录制的各段分析摘要。请综合所有段落，生成一份完整的总体摘要（200-500字）。

{segment_summaries}

请直接返回总结文本，不需要JSON格式。"""

DEFAULT_TEMPLATES = {
    "ecommerce": ECOMMERCE_TEMPLATE,
    "education": EDUCATION_TEMPLATE,
    "general": GENERAL_TEMPLATE,
}


def get_template(content_type: str, custom_templates: dict[str, str] | None = None) -> str:
    """Get the prompt template for the given content type."""
    if custom_templates and content_type in custom_templates:
        return custom_templates[content_type]
    return DEFAULT_TEMPLATES.get(content_type, GENERAL_TEMPLATE)


def format_time_display(seconds: float) -> str:
    """Format seconds into MM:SS display string."""
    mins = int(seconds) // 60
    secs = int(seconds) % 60
    return f"{mins:02d}:{secs:02d}"
```

- [ ] **Step 2: Verify import works**

Run: `cd sidecar && python3 -c "from analysis.prompt_templates import get_template, DEFAULT_TEMPLATES; print('OK', list(DEFAULT_TEMPLATES.keys()))"`
Expected: `OK ['ecommerce', 'education', 'general']`

- [ ] **Step 3: Commit**

```bash
git add sidecar/analysis/prompt_templates.py
git commit -m "feat(phase2): built-in prompt templates for content analysis"
```

---

### Task 3: Content Analyzer Engine

**Files:**
- Create: `sidecar/analysis/content_analyzer.py`
- Create: `sidecar/tests/test_content_analyzer.py`

- [ ] **Step 1: Write failing tests**

Create `sidecar/tests/test_content_analyzer.py`:

```python
"""Tests for the content analysis engine."""

import json
import os
import tempfile

import pytest
from unittest.mock import MagicMock, patch

from analysis.content_analyzer import ContentAnalyzer
from analysis.storage import ExtractionDB


@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        # Insert test transcripts
        db.insert_transcript(0.0, 30.0, "这个牛仔裤今天特价69元", 0.95, "local")
        db.insert_transcript(30.0, 60.0, "原价200多，限时优惠", 0.95, "local")
        # Insert test keyframe
        db.insert_keyframe(15.0, "/tmp/frame.png", "牛仔裤 ¥69 原价¥239", 0.8, "cloud")
        yield {"db": db, "session_dir": tmpdir}
        db.close()


def test_analyzer_segments_data(env):
    """Analyzer correctly merges transcripts and keyframes into segments."""
    analyzer = ContentAnalyzer(
        db=env["db"], session_dir=env["session_dir"],
        cloud_client=MagicMock(available=False),
        content_type="ecommerce", custom_prompt="",
    )
    segments = analyzer._build_segments(window_seconds=300.0)
    assert len(segments) == 1
    assert "牛仔裤今天特价69元" in segments[0]["transcript_text"]
    assert "¥69" in segments[0]["ocr_text"]


def test_analyzer_runs_analysis(env):
    """Analyzer calls AI and stores results."""
    mock_client = MagicMock()
    mock_client.available = True
    mock_response = json.dumps({
        "summary": "主播推销牛仔裤，特价69元",
        "key_info": [{"type": "product", "content": "牛仔裤 ¥69", "timestamp": 15.0}],
        "events": [{"event": "价格公布", "timestamp": 15.0, "description": "特价"}],
    })
    mock_client._chat_with_text = MagicMock(return_value=mock_response)

    analyzer = ContentAnalyzer(
        db=env["db"], session_dir=env["session_dir"],
        cloud_client=mock_client,
        content_type="ecommerce", custom_prompt="",
    )

    with patch.object(analyzer, "_call_ai", return_value=mock_response):
        analyzer.analyze()

    segs = env["db"].query_analysis_segments(0.0, 999.0)
    assert len(segs) >= 1
    assert "牛仔裤" in segs[0]["summary"]

    meta = env["db"].get_analysis_meta()
    assert meta is not None
    assert meta["status"] == "done"


def test_analyzer_auto_detect_type(env):
    """When content_type is 'auto', analyzer detects type from content."""
    mock_client = MagicMock()
    mock_client.available = True

    analyzer = ContentAnalyzer(
        db=env["db"], session_dir=env["session_dir"],
        cloud_client=mock_client,
        content_type="auto", custom_prompt="",
    )

    with patch.object(analyzer, "_call_ai", side_effect=["ecommerce", json.dumps({
        "summary": "test", "key_info": [], "events": [],
    }), "总结"]):
        analyzer.analyze()

    meta = env["db"].get_analysis_meta()
    assert meta["content_type"] == "ecommerce"


def test_analyzer_generates_report(env):
    """Analyzer generates markdown report file."""
    mock_client = MagicMock()
    mock_client.available = True
    mock_response = json.dumps({
        "summary": "测试摘要",
        "key_info": [],
        "events": [],
    })

    analyzer = ContentAnalyzer(
        db=env["db"], session_dir=env["session_dir"],
        cloud_client=mock_client,
        content_type="ecommerce", custom_prompt="",
    )

    with patch.object(analyzer, "_call_ai", return_value=mock_response):
        analyzer.analyze()

    report_path = os.path.join(env["session_dir"], "analysis_report.md")
    assert os.path.exists(report_path)
    content = open(report_path).read()
    assert "分析报告" in content


def test_analyzer_handles_api_failure(env):
    """Analyzer handles AI API failure gracefully."""
    mock_client = MagicMock()
    mock_client.available = True

    analyzer = ContentAnalyzer(
        db=env["db"], session_dir=env["session_dir"],
        cloud_client=mock_client,
        content_type="ecommerce", custom_prompt="",
    )

    with patch.object(analyzer, "_call_ai", side_effect=Exception("API error")):
        analyzer.analyze()

    meta = env["db"].get_analysis_meta()
    assert meta["status"] == "error"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd sidecar && python3 -m pytest tests/test_content_analyzer.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Implement ContentAnalyzer**

Create `sidecar/analysis/content_analyzer.py`:

```python
"""Content analysis engine: segments extraction data, calls AI, stores results."""

import json
import os
from typing import Optional

from loguru import logger

from analysis.cloud_api import CloudAPIClient
from analysis.prompt_templates import (
    CLASSIFICATION_PROMPT,
    FULL_SUMMARY_PROMPT,
    SEGMENT_ANALYSIS_PROMPT,
    format_time_display,
    get_template,
)
from analysis.report_generator import generate_report
from analysis.storage import ExtractionDB


class ContentAnalyzer:
    """
    Analyzes extracted content using AI.

    Reads transcripts and keyframes from session.db, splits into
    time-windowed segments, sends each to the AI API, and stores
    structured results back into session.db.
    """

    def __init__(
        self,
        db: ExtractionDB,
        session_dir: str,
        cloud_client: CloudAPIClient,
        content_type: str = "auto",
        custom_prompt: str = "",
        prompt_template: Optional[str] = None,
        window_seconds: float = 300.0,
    ) -> None:
        self._db = db
        self._session_dir = session_dir
        self._cloud = cloud_client
        self._content_type = content_type
        self._custom_prompt = custom_prompt
        self._prompt_template = prompt_template
        self._window_seconds = window_seconds

    def analyze(self) -> None:
        """Run the full analysis pipeline."""
        # Clear previous analysis results
        self._db.clear_analysis()

        # Resolve content type
        resolved_type = self._content_type
        if resolved_type == "auto":
            resolved_type = self._detect_content_type()
            logger.info("Auto-detected content type: {}", resolved_type)

        # Get prompt template
        template = self._prompt_template or get_template(resolved_type)

        self._db.set_analysis_meta(
            content_type=resolved_type, full_summary=None,
            prompt_template=template, status="running",
        )

        try:
            # Build time-windowed segments
            segments = self._build_segments(self._window_seconds)
            if not segments:
                logger.warning("No content to analyze")
                self._db.set_analysis_meta(
                    content_type=resolved_type, full_summary="无可分析的内容",
                    prompt_template=template, status="done",
                )
                return

            # Analyze each segment
            segment_summaries = []
            for i, seg in enumerate(segments):
                logger.info("Analyzing segment {}/{} [{}-{}]",
                            i + 1, len(segments),
                            format_time_display(seg["start_time"]),
                            format_time_display(seg["end_time"]))
                try:
                    result = self._analyze_segment(seg, template)
                    self._db.insert_analysis_segment(
                        start_time=seg["start_time"],
                        end_time=seg["end_time"],
                        summary=result.get("summary", ""),
                        key_info=json.dumps(result.get("key_info", []), ensure_ascii=False),
                        events=json.dumps(result.get("events", []), ensure_ascii=False),
                        content_type=resolved_type,
                        status="done",
                    )
                    segment_summaries.append(result.get("summary", ""))
                except Exception as exc:
                    logger.error("Segment analysis failed: {}", exc)
                    self._db.insert_analysis_segment(
                        start_time=seg["start_time"],
                        end_time=seg["end_time"],
                        summary=f"分析失败: {exc}",
                        key_info="[]", events="[]",
                        content_type=resolved_type,
                        status="error",
                    )

            # Generate full summary
            full_summary = self._generate_full_summary(segment_summaries)

            self._db.set_analysis_meta(
                content_type=resolved_type, full_summary=full_summary,
                prompt_template=template, status="done",
            )

            # Generate markdown report
            try:
                generate_report(self._db, self._session_dir)
                logger.info("Analysis report generated")
            except Exception as exc:
                logger.error("Report generation failed: {}", exc)

        except Exception as exc:
            logger.error("Analysis failed: {}", exc)
            self._db.set_analysis_meta(
                content_type=resolved_type, full_summary=None,
                prompt_template=template, status="error",
            )

    def _build_segments(self, window_seconds: float) -> list[dict]:
        """Merge transcripts and keyframes into time-windowed segments."""
        transcripts = self._db.query_transcripts(0.0, 999999.0)
        keyframes = self._db.query_keyframes(0.0, 999999.0)

        if not transcripts and not keyframes:
            return []

        # Find total duration
        max_time = 0.0
        for t in transcripts:
            max_time = max(max_time, t["end_time"])
        for k in keyframes:
            max_time = max(max_time, k["timestamp"])

        segments = []
        start = 0.0
        while start < max_time:
            end = min(start + window_seconds, max_time + 1)

            # Collect transcripts in this window
            window_transcripts = [
                t["text"] for t in transcripts
                if t["end_time"] > start and t["start_time"] < end and t["text"]
            ]

            # Collect OCR text from keyframes in this window
            window_ocr = [
                k["ocr_text"] for k in keyframes
                if start <= k["timestamp"] < end and k.get("ocr_text")
            ]

            if window_transcripts or window_ocr:
                segments.append({
                    "start_time": start,
                    "end_time": min(end, max_time),
                    "transcript_text": "\n".join(window_transcripts),
                    "ocr_text": "\n".join(window_ocr),
                })

            start += window_seconds

        return segments

    def _detect_content_type(self) -> str:
        """Use AI to detect content type from first few transcripts."""
        transcripts = self._db.query_transcripts(0.0, 999999.0)
        sample_text = " ".join(t["text"] for t in transcripts[:5] if t["text"])
        if not sample_text:
            return "general"

        try:
            prompt = f"{CLASSIFICATION_PROMPT}\n\n内容片段:\n{sample_text[:500]}"
            response = self._call_ai(prompt)
            response = response.strip().lower()
            if "ecommerce" in response:
                return "ecommerce"
            elif "education" in response:
                return "education"
            return "general"
        except Exception as exc:
            logger.warning("Content type detection failed: {}", exc)
            return "general"

    def _analyze_segment(self, segment: dict, template: str) -> dict:
        """Analyze a single time-windowed segment."""
        prompt = SEGMENT_ANALYSIS_PROMPT.format(
            start_time=format_time_display(segment["start_time"]),
            end_time=format_time_display(segment["end_time"]),
            transcript_text=segment["transcript_text"] or "(无语音内容)",
            ocr_text=segment["ocr_text"] or "(无画面文字)",
            custom_prompt=self._custom_prompt,
        )

        system_prompt = f"你是一个直播内容分析专家。{template}"
        full_prompt = f"{system_prompt}\n\n{prompt}"

        response = self._call_ai(full_prompt)
        return self._parse_json_response(response)

    def _generate_full_summary(self, segment_summaries: list[str]) -> str:
        """Generate an overall summary from segment summaries."""
        valid_summaries = [s for s in segment_summaries if s and "分析失败" not in s]
        if not valid_summaries:
            return "无法生成总结"

        summaries_text = "\n\n".join(
            f"第{i+1}段: {s}" for i, s in enumerate(valid_summaries)
        )
        prompt = FULL_SUMMARY_PROMPT.format(segment_summaries=summaries_text)

        try:
            return self._call_ai(prompt)
        except Exception as exc:
            logger.warning("Full summary generation failed: {}", exc)
            return "\n\n".join(valid_summaries)

    def _call_ai(self, prompt: str) -> str:
        """Call the OpenAI-compatible API with a text prompt."""
        if not self._cloud.available:
            raise RuntimeError("AI API not available")

        url = f"{self._cloud.base_url}/chat/completions"
        body = {
            "model": self._cloud.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 4096,
            "temperature": 0.3,
        }
        resp = self._cloud._http.post(url, headers=self._cloud._auth_headers(), json=body)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices", [])
        if not choices:
            return ""
        return choices[0].get("message", {}).get("content", "")

    @staticmethod
    def _parse_json_response(response: str) -> dict:
        """Parse JSON from AI response, handling markdown code blocks."""
        text = response.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try to find JSON object in the response
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                try:
                    return json.loads(text[start:end])
                except json.JSONDecodeError:
                    pass
            return {"summary": text, "key_info": [], "events": []}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd sidecar && python3 -m pytest tests/test_content_analyzer.py -v`
Expected: FAIL — report_generator not yet created (needed for import)

- [ ] **Step 5: Commit (after Task 4 creates report_generator)**

---

### Task 4: Report Generator

**Files:**
- Create: `sidecar/analysis/report_generator.py`
- Create: `sidecar/tests/test_report_generator.py`

- [ ] **Step 1: Write failing tests**

Create `sidecar/tests/test_report_generator.py`:

```python
"""Tests for Markdown report generation."""

import json
import os
import tempfile

import pytest

from analysis.report_generator import generate_report
from analysis.storage import ExtractionDB


@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        # Insert analysis data
        db.set_analysis_meta("ecommerce", "这是一场电商直播", "test template", "done")
        db.insert_analysis_segment(
            0.0, 300.0, "主播推销牛仔裤特价69元",
            json.dumps([{"type": "product", "content": "牛仔裤 ¥69", "timestamp": 15.0}]),
            json.dumps([{"event": "价格公布", "timestamp": 15.0, "description": "特价69"}]),
            "ecommerce",
        )
        db.insert_analysis_segment(
            300.0, 600.0, "主播展示搭配方案",
            json.dumps([{"type": "product", "content": "马甲 ¥89", "timestamp": 320.0}]),
            json.dumps([]),
            "ecommerce",
        )
        yield {"db": db, "session_dir": tmpdir}
        db.close()


def test_generate_report_creates_file(env):
    generate_report(env["db"], env["session_dir"])
    report_path = os.path.join(env["session_dir"], "analysis_report.md")
    assert os.path.exists(report_path)


def test_report_contains_summary(env):
    generate_report(env["db"], env["session_dir"])
    content = open(os.path.join(env["session_dir"], "analysis_report.md")).read()
    assert "电商直播" in content
    assert "这是一场电商直播" in content


def test_report_contains_segments(env):
    generate_report(env["db"], env["session_dir"])
    content = open(os.path.join(env["session_dir"], "analysis_report.md")).read()
    assert "牛仔裤" in content
    assert "马甲" in content
    assert "00:00" in content


def test_report_contains_key_info_table(env):
    generate_report(env["db"], env["session_dir"])
    content = open(os.path.join(env["session_dir"], "analysis_report.md")).read()
    assert "¥69" in content
    assert "¥89" in content
```

- [ ] **Step 2: Implement report generator**

Create `sidecar/analysis/report_generator.py`:

```python
"""Generate Markdown analysis reports from session data."""

import json
import os
from typing import Optional

from analysis.prompt_templates import format_time_display
from analysis.storage import ExtractionDB


def generate_report(db: ExtractionDB, session_dir: str) -> str:
    """
    Generate a Markdown report from analysis results in session.db.

    Returns the path to the generated report file.
    """
    meta = db.get_analysis_meta()
    segments = db.query_analysis_segments(0.0, 999999.0)

    lines: list[str] = []
    lines.append("# 直播内容分析报告\n")

    # Meta info
    dir_name = os.path.basename(session_dir)
    content_type_labels = {
        "ecommerce": "电商直播",
        "education": "知识教育",
        "general": "综合内容",
    }
    ct = meta["content_type"] if meta else "unknown"
    lines.append(f"**录制标识：** {dir_name}")
    lines.append(f"**内容类型：** {content_type_labels.get(ct, ct)}")
    if segments:
        total_secs = segments[-1]["end_time"]
        mins = int(total_secs) // 60
        secs = int(total_secs) % 60
        lines.append(f"**总时长：** {mins}分{secs}秒")
    lines.append("")

    # Full summary
    if meta and meta.get("full_summary"):
        lines.append("## 总体摘要\n")
        lines.append(meta["full_summary"])
        lines.append("")

    # Timeline details
    if segments:
        lines.append("## 时间线详情\n")
        for seg in segments:
            start = format_time_display(seg["start_time"])
            end = format_time_display(seg["end_time"])
            lines.append(f"### [{start} - {end}]\n")

            if seg.get("summary"):
                lines.append(f"**摘要：** {seg['summary']}\n")

            key_info = json.loads(seg.get("key_info", "[]"))
            if key_info:
                lines.append("**关键信息：**")
                for info in key_info:
                    ts = format_time_display(info.get("timestamp", 0)) if info.get("timestamp") else ""
                    lines.append(f"- [{info.get('type', '')}] {info.get('content', '')} {f'({ts})' if ts else ''}")
                lines.append("")

            events = json.loads(seg.get("events", "[]"))
            if events:
                lines.append("**事件：**")
                for evt in events:
                    ts = format_time_display(evt.get("timestamp", 0))
                    lines.append(f"- {ts} {evt.get('event', '')} — {evt.get('description', '')}")
                lines.append("")

    # Key info summary table
    all_key_info = []
    for seg in segments:
        all_key_info.extend(json.loads(seg.get("key_info", "[]")))

    if all_key_info:
        lines.append("## 关键信息汇总\n")
        lines.append("| 类型 | 内容 | 时间点 |")
        lines.append("|------|------|--------|")
        for info in all_key_info:
            ts = format_time_display(info.get("timestamp", 0)) if info.get("timestamp") else "-"
            lines.append(f"| {info.get('type', '')} | {info.get('content', '')} | {ts} |")
        lines.append("")

    report_content = "\n".join(lines)
    report_path = os.path.join(session_dir, "analysis_report.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report_content)

    return report_path
```

- [ ] **Step 3: Run ALL tests (Task 3 + Task 4)**

Run: `cd sidecar && python3 -m pytest tests/test_content_analyzer.py tests/test_report_generator.py tests/test_analysis_storage.py -v`
Expected: All tests PASS

- [ ] **Step 4: Commit Tasks 3 and 4 together**

```bash
git add sidecar/analysis/content_analyzer.py sidecar/analysis/report_generator.py sidecar/tests/test_content_analyzer.py sidecar/tests/test_report_generator.py
git commit -m "feat(phase2): content analyzer engine and Markdown report generator"
```

---

### Task 5: Wire Analysis into Orchestrator + API

**Files:**
- Modify: `sidecar/models/session.py`
- Modify: `sidecar/analysis/orchestrator.py`
- Modify: `sidecar/capture/session_manager.py`
- Modify: `sidecar/api/session.py`
- Modify: `sidecar/storage/file_store.py`

- [ ] **Step 1: Extend SessionConfig**

In `sidecar/models/session.py`, add to SessionConfig after `audio_device_index`:

```python
    content_type: str = "auto"          # "auto" | "ecommerce" | "education" | "custom"
    custom_prompt: str = ""
    auto_analyze: bool = True
```

Add to RecordingEntry after `extraction_status`:

```python
    analysis_status: Optional[str] = None       # None | 'running' | 'done' | 'error'
    report_path: Optional[str] = None
```

- [ ] **Step 2: Wire orchestrator to auto-trigger analysis**

In `sidecar/analysis/orchestrator.py`:

Add to `__init__`:
```python
        self._analysis_config: dict = {}
```

In `start()`, save the config for later use:
```python
        self._analysis_config = {
            "content_type": config.get("content_type", "auto"),
            "custom_prompt": config.get("custom_prompt", ""),
            "auto_analyze": config.get("auto_analyze", True),
            "prompt_template": config.get("prompt_template"),
        }
```

In `_run_audio_processing()`, after ASR completes, trigger analysis:
```python
    def _run_audio_processing(self) -> None:
        try:
            if self._audio_transcriber:
                self._audio_transcriber.process_file()
        except Exception as exc:
            logger.error("Post-recording audio processing failed: {}", exc)
            if self._db:
                self._db.set_status("audio", "error", error_msg=str(exc))

        # Auto-trigger content analysis after ASR
        if self._analysis_config.get("auto_analyze") and self._db and self._cloud:
            try:
                from analysis.content_analyzer import ContentAnalyzer
                logger.info("Auto-triggering content analysis...")
                analyzer = ContentAnalyzer(
                    db=self._db,
                    session_dir=self._session_dir,
                    cloud_client=self._cloud,
                    content_type=self._analysis_config.get("content_type", "auto"),
                    custom_prompt=self._analysis_config.get("custom_prompt", ""),
                    prompt_template=self._analysis_config.get("prompt_template"),
                )
                analyzer.analyze()
            except Exception as exc:
                logger.error("Auto content analysis failed: {}", exc)

        if self._cloud:
            self._cloud.close()
        logger.info("Audio background processing finished")
```

Also save `session_dir` in `start()`:
```python
        self._session_dir = session_dir
```

- [ ] **Step 3: Pass new config fields through SessionManager**

In `sidecar/capture/session_manager.py`, add to the orchestrator config dict:
```python
                "content_type": config.content_type,
                "custom_prompt": config.custom_prompt,
                "auto_analyze": config.auto_analyze,
```

- [ ] **Step 4: Add analyze and analysis API endpoints**

In `sidecar/api/session.py`, add:

```python
from pydantic import BaseModel as PydanticBaseModel

class AnalyzeRequest(PydanticBaseModel):
    content_type: str = "auto"
    custom_prompt: str = ""
    prompt_template: Optional[str] = None

@router.post("/{session_id}/analyze")
async def analyze_session(session_id: str, request: AnalyzeRequest) -> dict:
    """Trigger content analysis for a session."""
    try:
        record = _session_manager._get_record(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    db_path = os.path.join(record.session_dir, "session.db")
    if not os.path.exists(db_path):
        raise HTTPException(status_code=400, detail="No extraction data found")

    from analysis.content_analyzer import ContentAnalyzer
    from analysis.cloud_api import CloudAPIClient

    db = ExtractionDB(db_path)
    cloud = CloudAPIClient(
        base_url=record.config.api_base_url,
        api_key=record.config.api_key,
        model=record.config.api_model,
    )
    cloud.probe_availability()

    if not cloud.available:
        db.close()
        cloud.close()
        raise HTTPException(status_code=503, detail="AI API not available")

    import threading
    def run_analysis():
        try:
            analyzer = ContentAnalyzer(
                db=db, session_dir=record.session_dir,
                cloud_client=cloud,
                content_type=request.content_type,
                custom_prompt=request.custom_prompt,
                prompt_template=request.prompt_template,
            )
            analyzer.analyze()
        finally:
            cloud.close()

    threading.Thread(target=run_analysis, daemon=True, name="ManualAnalysis").start()
    return {"status": "started"}


@router.get("/{session_id}/analysis")
async def get_analysis(session_id: str) -> dict:
    """Get analysis results for a session."""
    try:
        record = _session_manager._get_record(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    db_path = os.path.join(record.session_dir, "session.db")
    if not os.path.exists(db_path):
        return {"meta": None, "segments": [], "report_path": None}

    db = ExtractionDB(db_path)
    try:
        meta = db.get_analysis_meta()
        segments = db.query_analysis_segments(0.0, 999999.0)
        report_path = os.path.join(record.session_dir, "analysis_report.md")
        return {
            "meta": meta,
            "segments": segments,
            "report_path": report_path if os.path.exists(report_path) else None,
        }
    finally:
        db.close()
```

- [ ] **Step 5: Update RecordingEntry in file_store.py**

In `sidecar/storage/file_store.py`, inside the session_db reading block, add after extraction_status:

```python
                # Read analysis status
                analysis_status = None
                report_path_val = None
                try:
                    meta_row = conn.execute("SELECT status FROM analysis_meta LIMIT 1").fetchone()
                    if meta_row:
                        analysis_status = meta_row["status"]
                    report_file = child / "analysis_report.md"
                    if report_file.exists():
                        report_path_val = str(report_file)
                except Exception:
                    pass
```

And pass these to the RecordingEntry constructor:
```python
                analysis_status=analysis_status,
                report_path=report_path_val,
```

- [ ] **Step 6: Run all tests**

Run: `cd sidecar && python3 -m pytest tests/ -v`
Expected: All tests PASS

- [ ] **Step 7: Commit**

```bash
git add sidecar/models/session.py sidecar/analysis/orchestrator.py sidecar/capture/session_manager.py sidecar/api/session.py sidecar/storage/file_store.py
git commit -m "feat(phase2): wire content analysis into orchestrator and API"
```

---

### Task 6: Frontend — Analysis Config UI

**Files:**
- Modify: `src/stores/sessionStore.ts`
- Modify: `src/lib/api.ts`
- Modify: `src/components/StreamPanel/CaptureControls.tsx`

- [ ] **Step 1: Add analysis fields to Zustand store**

In `src/stores/sessionStore.ts`, add to SessionStore interface:
```typescript
  contentType: string
  customPrompt: string
  autoAnalyze: boolean
  promptTemplates: Record<string, string>
  setContentType: (v: string) => void
  setCustomPrompt: (v: string) => void
  setAutoAnalyze: (v: boolean) => void
  setPromptTemplates: (v: Record<string, string>) => void
```

Initial values and setters (with default templates):
```typescript
  contentType: 'auto',
  customPrompt: '',
  autoAnalyze: true,
  promptTemplates: {},
```

Add all new fields to `partialize`.

- [ ] **Step 2: Update API types and functions**

In `src/lib/api.ts`, add to StartSessionConfig:
```typescript
  content_type?: string
  custom_prompt?: string
  auto_analyze?: boolean
```

Add body fields in startSession().

Add new API function:
```typescript
export async function triggerAnalysis(
  sessionId: string,
  config: { content_type?: string; custom_prompt?: string; prompt_template?: string }
): Promise<{ status: string }> {
  const response = await fetch(`${SIDECAR_URL}/session/${sessionId}/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  }).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })
  return handleResponse<{ status: string }>(response)
}
```

- [ ] **Step 3: Add analysis config UI to CaptureControls**

Add content type selector, custom prompt textarea, auto-analyze toggle, and template editor to the analysis settings section in CaptureControls.tsx. Content type dropdown options: 自动识别/电商直播/知识教育/自定义. Template editor is a collapsible textarea that shows the current template for the selected type. Auto-analyze toggle below the template editor.

- [ ] **Step 4: Verify TypeScript + tests**

Run: `npx tsc --noEmit && npx vitest run`
Expected: Clean compile, all tests pass

- [ ] **Step 5: Commit**

```bash
git add src/stores/sessionStore.ts src/lib/api.ts src/components/StreamPanel/CaptureControls.tsx
git commit -m "feat(phase2): frontend analysis config with content type, prompts, and templates"
```

---

### Task 7: Frontend — Recording History Analysis Actions

**Files:**
- Modify: `src/stores/sessionStore.ts` (add types)
- Modify: `src/components/RecordingHistory/RecordingHistory.tsx`

- [ ] **Step 1: Add analysis status types**

In `src/stores/sessionStore.ts`, update RecordingEntry:
```typescript
  analysis_status: string | null
  report_path: string | null
```

- [ ] **Step 2: Update RecordingHistory with analysis actions**

Add to RecordingRow:
- Show analysis status alongside extraction status (待分析/分析中/已完成/失败)
- "分析" button — calls `triggerAnalysis()` (visible when status is null or error)
- "报告" button — opens analysis_report.md via `openUrl('file://...')` (visible when status is 'done' and report_path exists)

Update auto-refresh to also check for `analysis_status === 'running'`.

- [ ] **Step 3: Verify TypeScript + tests**

Run: `npx tsc --noEmit && npx vitest run`
Expected: Clean compile, all tests pass

- [ ] **Step 4: Commit**

```bash
git add src/stores/sessionStore.ts src/components/RecordingHistory/RecordingHistory.tsx
git commit -m "feat(phase2): analysis status display and manual trigger in recording history"
```

---

### Task 8: Integration Test + Sidecar Restart

- [ ] **Step 1: Run all Python tests**

```bash
cd sidecar && python3 -m pytest tests/ -v
```
Expected: All tests PASS

- [ ] **Step 2: Run all frontend tests**

```bash
npx tsc --noEmit && npx vitest run
```
Expected: Clean compile, all tests PASS

- [ ] **Step 3: Restart app and smoke test**

```bash
# Kill existing processes
lsof -ti :1420 | xargs kill -9; lsof -ti :8008 | xargs kill -9; sleep 1
pnpm tauri dev
```

Manual test:
1. Select content type (e.g., 电商直播)
2. Optionally add custom prompt
3. Ensure "录制结束后自动分析" is enabled
4. Start recording for 30+ seconds
5. Stop recording
6. Watch recording history — should show extraction progress then analysis progress
7. When analysis completes, click "报告" to view Markdown report

- [ ] **Step 4: Commit final state**

```bash
git add -A
git commit -m "feat(phase2): content analysis layer complete with auto-trigger and reports"
```

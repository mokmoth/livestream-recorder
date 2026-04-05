"""Content analysis engine: segments extraction data, calls AI, stores results."""

import json
import os
from typing import Optional

from loguru import logger

from analysis.cloud_api import CloudAPIClient
from analysis.prompt_templates import (
    CLASSIFICATION_PROMPT, FULL_SUMMARY_PROMPT, SEGMENT_ANALYSIS_PROMPT,
    format_time_display, get_template,
)
from analysis.report_generator import generate_report
from analysis.storage import ExtractionDB


class ContentAnalyzer:
    def __init__(self, db: ExtractionDB, session_dir: str, cloud_client: CloudAPIClient,
                 content_type: str = "auto", custom_prompt: str = "",
                 prompt_template: Optional[str] = None, window_seconds: float = 300.0,
                 max_workers: int = 3) -> None:
        self._db = db
        self._session_dir = session_dir
        self._cloud = cloud_client
        self._content_type = content_type
        self._custom_prompt = custom_prompt
        self._prompt_template = prompt_template
        self._window_seconds = window_seconds
        self._max_workers = max_workers

    def analyze(self) -> None:
        self._db.clear_analysis()
        resolved_type = self._content_type
        if resolved_type == "auto":
            resolved_type = self._detect_content_type()
            logger.info("Auto-detected content type: {}", resolved_type)

        template = self._prompt_template or get_template(resolved_type)
        self._db.set_analysis_meta(content_type=resolved_type, full_summary=None,
                                    prompt_template=template, status="running")
        try:
            segments = self._build_segments(self._window_seconds)
            if not segments:
                self._db.set_analysis_meta(content_type=resolved_type, full_summary="无可分析的内容",
                                            prompt_template=template, status="done")
                return

            from concurrent.futures import ThreadPoolExecutor, as_completed

            segment_summaries = [""] * len(segments)

            def analyze_one(idx_seg):
                idx, seg = idx_seg
                logger.info("Analyzing segment {}/{} [{}-{}]", idx+1, len(segments),
                            format_time_display(seg["start_time"]), format_time_display(seg["end_time"]))
                try:
                    result = self._analyze_segment(seg, template)
                    self._db.insert_analysis_segment(
                        start_time=seg["start_time"], end_time=seg["end_time"],
                        summary=result.get("summary", ""),
                        key_info=json.dumps(result.get("key_info", []), ensure_ascii=False),
                        events=json.dumps(result.get("events", []), ensure_ascii=False),
                        content_type=resolved_type,
                    )
                    return idx, result.get("summary", ""), None
                except Exception as exc:
                    logger.error("Segment {} analysis failed: {}", idx+1, exc)
                    self._db.insert_analysis_segment(
                        start_time=seg["start_time"], end_time=seg["end_time"],
                        summary=f"分析失败: {exc}", key_info="[]", events="[]",
                        content_type=resolved_type, status="error",
                    )
                    return idx, "", exc

            with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
                futures = [pool.submit(analyze_one, (i, seg)) for i, seg in enumerate(segments)]
                for future in as_completed(futures):
                    idx, summary, error = future.result()
                    segment_summaries[idx] = summary

            # Generate full summary from successful segments
            valid_summaries = [s for s in segment_summaries if s and "分析失败" not in s]
            full_summary = self._generate_full_summary(valid_summaries)

            # Check for partial failures
            all_segs = self._db.query_analysis_segments(0.0, 999999.0)
            error_count = sum(1 for s in all_segs if s["status"] == "error")
            all_failed = error_count == len(all_segs)
            if all_failed:
                final_status = "error"
            elif error_count > 0:
                final_status = "partial"
            else:
                final_status = "done"

            self._db.set_analysis_meta(
                content_type=resolved_type, full_summary=full_summary,
                prompt_template=template, status=final_status,
            )
            try:
                generate_report(self._db, self._session_dir)
            except Exception as exc:
                logger.error("Report generation failed: {}", exc)

        except Exception as exc:
            logger.error("Analysis failed: {}", exc)
            self._db.set_analysis_meta(content_type=resolved_type, full_summary=None,
                                        prompt_template=template, status="error")

    def _build_segments(self, window_seconds: float) -> list:
        transcripts = self._db.query_transcripts(0.0, 999999.0)
        keyframes = self._db.query_keyframes(0.0, 999999.0)
        if not transcripts and not keyframes:
            return []
        max_time = 0.0
        for t in transcripts:
            max_time = max(max_time, t["end_time"])
        for k in keyframes:
            max_time = max(max_time, k["timestamp"])

        segments = []
        start = 0.0
        while start < max_time:
            end = min(start + window_seconds, max_time + 1)
            window_transcripts = [t["text"] for t in transcripts if t["end_time"] > start and t["start_time"] < end and t["text"]]
            window_ocr = [k["ocr_text"] for k in keyframes if start <= k["timestamp"] < end and k.get("ocr_text")]
            if window_transcripts or window_ocr:
                segments.append({
                    "start_time": start, "end_time": min(end, max_time),
                    "transcript_text": "\n".join(window_transcripts),
                    "ocr_text": "\n".join(window_ocr),
                })
            start += window_seconds
        return segments

    def _detect_content_type(self) -> str:
        transcripts = self._db.query_transcripts(0.0, 999999.0)
        sample = " ".join(t["text"] for t in transcripts[:5] if t["text"])
        if not sample:
            return "general"
        try:
            prompt = f"{CLASSIFICATION_PROMPT}\n\n内容片段:\n{sample[:500]}"
            resp = self._call_ai(prompt)
            resp = resp.strip().lower()
            if "ecommerce" in resp: return "ecommerce"
            elif "education" in resp: return "education"
            return "general"
        except Exception:
            return "general"

    def _analyze_segment(self, segment: dict, template: str) -> dict:
        prompt = SEGMENT_ANALYSIS_PROMPT.format(
            start_time=format_time_display(segment["start_time"]),
            end_time=format_time_display(segment["end_time"]),
            transcript_text=segment["transcript_text"] or "(无语音内容)",
            ocr_text=segment["ocr_text"] or "(无画面文字)",
            custom_prompt=self._custom_prompt,
        )
        full_prompt = f"你是一个直播内容分析专家。{template}\n\n{prompt}"
        response = self._call_ai(full_prompt)
        return self._parse_json_response(response)

    def _generate_full_summary(self, segment_summaries: list) -> str:
        valid = [s for s in segment_summaries if s and "分析失败" not in s]
        if not valid:
            return "无法生成总结"
        text = "\n\n".join(f"第{i+1}段: {s}" for i, s in enumerate(valid))
        prompt = FULL_SUMMARY_PROMPT.format(segment_summaries=text)
        try:
            return self._call_ai(prompt)
        except Exception:
            return "\n\n".join(valid)

    def _call_ai(self, prompt: str) -> str:
        if not self._cloud.available:
            raise RuntimeError("AI API not available")
        url = f"{self._cloud.base_url}/chat/completions"
        body = {"model": self._cloud.model, "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 4096, "temperature": 0.3}
        # Timeout scales with prompt size: base 60s + 1s per 500 chars, min 60s, no upper cap
        timeout = max(60.0, 60.0 + len(prompt) / 500)
        logger.debug("AI request to {} (prompt length={}, timeout={}s)", url, len(prompt), int(timeout))
        resp = self._cloud._http.post(url, headers=self._cloud._auth_headers(), json=body, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices", [])
        result = choices[0].get("message", {}).get("content", "") if choices else ""
        logger.debug("AI response received (length={})", len(result))
        return result

    @staticmethod
    def _parse_json_response(response: str) -> dict:
        text = response.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                try: return json.loads(text[start:end])
                except json.JSONDecodeError: pass
            return {"summary": text, "key_info": [], "events": []}

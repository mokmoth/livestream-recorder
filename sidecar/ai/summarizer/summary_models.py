"""Pydantic models for LLM-generated summary output."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class Chapter(BaseModel):
    """A thematic chapter within the livestream summary."""

    heading: str
    start_sec: int
    end_sec: int
    summary: str
    audience_feedback: Optional[str] = None


class SummaryResult(BaseModel):
    """Full structured summary of a livestream session."""

    title: str
    chapters: list[Chapter]
    overall_tone: str

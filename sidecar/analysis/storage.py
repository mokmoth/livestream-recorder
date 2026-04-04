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
        """)
        self._conn.commit()

    def list_tables(self) -> list[str]:
        cursor = self._conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        return [row[0] for row in cursor.fetchall()]

    def insert_transcript(self, start_time: float, end_time: float, text: str, confidence: float, source: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO transcripts (start_time, end_time, text, confidence, source) VALUES (?, ?, ?, ?, ?)",
                (start_time, end_time, text, confidence, source),
            )
            self._conn.commit()

    def query_transcripts(self, from_time: float, to_time: float) -> list[dict]:
        cursor = self._conn.execute(
            "SELECT * FROM transcripts WHERE end_time >= ? AND end_time <= ? ORDER BY start_time",
            (from_time, to_time),
        )
        return [dict(row) for row in cursor.fetchall()]

    def insert_keyframe(self, timestamp: float, image_path: str, ocr_text: Optional[str], scene_score: float, source: str) -> None:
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

    def set_status(self, pipeline: str, status: str, progress: float = 0.0, error_msg: Optional[str] = None) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO extraction_status (pipeline, status, progress, error_msg)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(pipeline) DO UPDATE SET status=?, progress=?, error_msg=?""",
                (pipeline, status, progress, error_msg, status, progress, error_msg),
            )
            self._conn.commit()

    def get_status(self, pipeline: str) -> Optional[dict]:
        cursor = self._conn.execute("SELECT * FROM extraction_status WHERE pipeline = ?", (pipeline,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def get_all_statuses(self) -> list[dict]:
        cursor = self._conn.execute("SELECT * FROM extraction_status ORDER BY pipeline")
        return [dict(row) for row in cursor.fetchall()]

    def insert_analysis_segment(self, start_time, end_time, summary, key_info, events, content_type, status="done"):
        with self._lock:
            self._conn.execute(
                "INSERT INTO analysis_segments (start_time, end_time, summary, key_info, events, content_type, status) VALUES (?,?,?,?,?,?,?)",
                (start_time, end_time, summary, key_info, events, content_type, status))
            self._conn.commit()

    def query_analysis_segments(self, from_time, to_time):
        cursor = self._conn.execute(
            "SELECT * FROM analysis_segments WHERE start_time >= ? AND end_time <= ? ORDER BY start_time",
            (from_time, to_time))
        return [dict(row) for row in cursor.fetchall()]

    def clear_analysis(self):
        with self._lock:
            self._conn.execute("DELETE FROM analysis_segments")
            self._conn.execute("DELETE FROM analysis_meta")
            self._conn.commit()

    def set_analysis_meta(self, content_type, full_summary, prompt_template, status):
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute("DELETE FROM analysis_meta")
            self._conn.execute(
                "INSERT INTO analysis_meta (content_type, full_summary, prompt_template, analyzed_at, status) VALUES (?,?,?,?,?)",
                (content_type, full_summary, prompt_template, now, status))
            self._conn.commit()

    def get_analysis_meta(self):
        cursor = self._conn.execute("SELECT * FROM analysis_meta LIMIT 1")
        row = cursor.fetchone()
        return dict(row) if row else None

    def close(self) -> None:
        self._conn.close()

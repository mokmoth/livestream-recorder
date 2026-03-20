"""FTS5-based full-text search index for session transcript and danmaku content."""

import json
import re
import sqlite3
import threading
from pathlib import Path

from loguru import logger

# Session dir name pattern: YYYY-MM-DD_HH-mm[_alias]
_SESSION_DIR_PATTERN = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})_\d{2}-\d{2}"
)


class SearchIndex:
    """In-memory SQLite FTS5 index over session transcript and danmaku data.

    Thread-safe: all connection access is guarded by a threading.Lock.
    """

    def __init__(self, base_dir: str) -> None:
        self._base_dir = base_dir
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()

    def build(self) -> None:
        """Create the FTS5 virtual table and populate from all session JSONL files."""
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.execute(
            "CREATE VIRTUAL TABLE session_content USING fts5("
            "session_id, event_type, text, timestamp_sec UNINDEXED, "
            "tokenize='unicode61'"
            ")"
        )

        base = Path(self._base_dir)
        if not base.exists():
            with self._lock:
                self._conn = conn
            return

        row_count = 0
        for entry in base.iterdir():
            if not entry.is_dir():
                continue
            match = _SESSION_DIR_PATTERN.match(entry.name)
            if not match:
                continue

            session_id = entry.name

            # Index transcript entries
            transcript_path = entry / "transcript.jsonl"
            if transcript_path.exists():
                for record in _read_jsonl(transcript_path):
                    text = record.get("text", "")
                    ts = record.get("start", 0.0)
                    conn.execute(
                        "INSERT INTO session_content(session_id, event_type, text, timestamp_sec) "
                        "VALUES (?, ?, ?, ?)",
                        (session_id, "transcript", text, str(ts)),
                    )
                    row_count += 1

            # Index danmaku entries
            danmaku_path = entry / "danmaku.jsonl"
            if danmaku_path.exists():
                for record in _read_jsonl(danmaku_path):
                    text = record.get("text", "")
                    ts = record.get("timestamp_sec", 0.0)
                    conn.execute(
                        "INSERT INTO session_content(session_id, event_type, text, timestamp_sec) "
                        "VALUES (?, ?, ?, ?)",
                        (session_id, "danmaku", text, str(ts)),
                    )
                    row_count += 1

        conn.commit()

        with self._lock:
            if self._conn is not None:
                self._conn.close()
            self._conn = conn

        logger.info("Search index built: {} rows from {}", row_count, self._base_dir)

    def search(
        self,
        query: str,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict]:
        """Search the FTS5 index for entries matching *query*.

        Args:
            query: Search keyword(s). A ``*`` suffix is appended for prefix matching
                   (improves CJK character matching with unicode61 tokenizer).
            date_from: Optional inclusive lower bound date (YYYY-MM-DD). Filters
                       by session_id date prefix.
            date_to: Optional inclusive upper bound date (YYYY-MM-DD).

        Returns:
            List of dicts with keys: session_id, event_type, text, timestamp_sec.
            Empty list if no matches or index not built.
        """
        with self._lock:
            conn = self._conn

        if conn is None:
            return []

        if not query or not query.strip():
            return []

        # Sanitize query for FTS5: wrap tokens in double quotes to handle special chars
        sanitized = query.strip()
        # Append * for prefix matching (helps CJK with unicode61 tokenizer)
        fts_query = f'"{sanitized}"*'

        try:
            with self._lock:
                cursor = conn.execute(
                    "SELECT session_id, event_type, text, timestamp_sec "
                    "FROM session_content WHERE text MATCH ?",
                    (fts_query,),
                )
                rows = cursor.fetchall()
        except sqlite3.OperationalError:
            logger.warning("FTS5 query failed for: {}", query)
            return []

        results: list[dict] = []
        for session_id, event_type, text, timestamp_sec in rows:
            # Apply date filters based on session_id prefix
            session_date = session_id[:10]  # YYYY-MM-DD

            if date_from and session_date < date_from:
                continue
            if date_to and session_date > date_to:
                continue

            results.append({
                "session_id": session_id,
                "event_type": event_type,
                "text": text,
                "timestamp_sec": float(timestamp_sec),
            })

        return results

    def rebuild(self) -> None:
        """Drop the current index and rebuild from scratch."""
        self.build()


def _read_jsonl(path: Path) -> list[dict]:
    """Read a JSONL file and return a list of parsed dicts."""
    records: list[dict] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return records

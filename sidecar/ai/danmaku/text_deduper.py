"""Rolling window deduplication with TTL expiry and static element filtering."""

from collections import defaultdict


class TextDeduper:
    """Deduplicates danmaku text using a TTL-based rolling window.

    Features:
        - TTL-based expiry: texts re-appear after ttl_seconds (default 12s)
        - Static element filter: text appearing in >static_threshold of scans
          after 20 scans is treated as fixed UI element (username, watermark)
        - Short string filter: strings shorter than 2 chars are always dropped
        - Immutable pattern: expired entries removed via dict comprehension

    Uses session-relative monotonic timestamps.
    """

    def __init__(self, ttl_seconds: float = 12.0, static_threshold: float = 0.8) -> None:
        self._ttl = ttl_seconds
        self._static_threshold = static_threshold
        self._seen: dict[str, float] = {}  # text -> last_seen_timestamp
        self._scan_count: int = 0
        self._text_frequency: dict[str, int] = defaultdict(int)

    def process_scan(self, texts: list[str], ts: float) -> list[str]:
        """Filter texts to only those not seen within the TTL window.

        Args:
            texts: List of text strings from a single OCR scan.
            ts: Session-relative monotonic timestamp of this scan.

        Returns:
            List of new texts not seen within the TTL window, filtered for
            static elements and short strings.
        """
        self._scan_count += 1

        # Expire old entries via dict comprehension (immutable pattern)
        self._seen = {t: v for t, v in self._seen.items() if ts - v < self._ttl}

        new_texts: list[str] = []
        for text in texts:
            text = text.strip()

            # Filter empty and short strings
            if not text or len(text) < 2:
                continue

            # Track frequency for static element detection
            self._text_frequency[text] += 1

            # Filter static elements (appear in >80% of scans after 20 scan warmup)
            if (
                self._scan_count > 20
                and self._text_frequency[text] / self._scan_count > self._static_threshold
            ):
                continue

            # Only emit if not seen within TTL window
            if text not in self._seen:
                new_texts.append(text)
                self._seen[text] = ts

        return new_texts

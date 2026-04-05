"""Background disk space monitoring during recording."""
import shutil
import threading
import time
from loguru import logger

WARNING_THRESHOLD_BYTES = 1024 * 1024 * 1024  # 1 GB
CRITICAL_THRESHOLD_BYTES = 500 * 1024 * 1024  # 500 MB
CHECK_INTERVAL = 30  # seconds

class DiskMonitor:
    def __init__(self, path: str, on_warning=None, on_critical=None):
        self._path = path
        self._on_warning = on_warning
        self._on_critical = on_critical
        self._running = False
        self._thread = None
        self._warning_sent = False
        self.free_bytes = 0

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True, name="DiskMonitor")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _monitor_loop(self):
        while self._running:
            try:
                usage = shutil.disk_usage(self._path)
                self.free_bytes = usage.free
                if usage.free < CRITICAL_THRESHOLD_BYTES:
                    logger.error("Disk space critical: {} MB remaining", usage.free // (1024*1024))
                    if self._on_critical:
                        self._on_critical(usage.free)
                    return
                if usage.free < WARNING_THRESHOLD_BYTES and not self._warning_sent:
                    logger.warning("Disk space low: {} MB remaining", usage.free // (1024*1024))
                    self._warning_sent = True
                    if self._on_warning:
                        self._on_warning(usage.free)
            except Exception as exc:
                logger.debug("Disk check failed: {}", exc)
            time.sleep(CHECK_INTERVAL)

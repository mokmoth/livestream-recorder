"""Serial FIFO queue for post-session processing (STT + summary).

Ensures that post-processing jobs run one at a time, preventing CPU overload
when multiple sessions stop simultaneously.
"""

import logging
import queue
import threading
from typing import Callable

logger = logging.getLogger(__name__)

# Sentinel value to signal the worker thread to shut down
_SENTINEL = None


class PostProcessingQueue:
    """Thread-safe serial FIFO queue for post-session background work.

    Jobs are enqueued via enqueue() and processed one at a time by an internal
    daemon worker thread.
    """

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._cancelled: set[str] = set()
        self._cancel_lock = threading.Lock()
        self._worker = threading.Thread(
            target=self._run_worker,
            daemon=True,
            name="PostProcessingQueue-worker",
        )
        self._worker.start()

    def enqueue(
        self,
        session_id: str,
        audio_path: str,
        session_dir: str,
        callback: Callable[[str, str, str], None],
    ) -> None:
        """Add a post-processing job to the queue.

        Args:
            session_id: Identifier for the session.
            audio_path: Path to the audio file for STT.
            session_dir: Path to the session directory.
            callback: Function to call with (session_id, audio_path, session_dir).
        """
        self._queue.put((session_id, audio_path, session_dir, callback))
        logger.info("Enqueued post-processing for session %s", session_id)

    def cancel(self, session_id: str) -> bool:
        """Cancel a pending job by session_id (only works if not yet started).

        Args:
            session_id: The session to cancel post-processing for.

        Returns:
            True if marked for cancellation, False otherwise.
        """
        with self._cancel_lock:
            self._cancelled.add(session_id)
        logger.info("Marked post-processing for session %s as cancelled", session_id)
        return True

    def stop(self) -> None:
        """Signal the worker to stop and wait for it to finish."""
        self._queue.put(_SENTINEL)
        self._worker.join(timeout=30)

    def _run_worker(self) -> None:
        """Worker loop: pull jobs from the queue and execute them serially."""
        while True:
            job = self._queue.get()
            if job is _SENTINEL:
                logger.info("PostProcessingQueue worker shutting down")
                break

            session_id, audio_path, session_dir, callback = job

            # Check if this job was cancelled before starting
            with self._cancel_lock:
                if session_id in self._cancelled:
                    self._cancelled.discard(session_id)
                    logger.info("Post-processing for session %s was cancelled, skipping", session_id)
                    self._queue.task_done()
                    continue

            try:
                logger.info("Post-processing started for session %s", session_id)
                callback(session_id, audio_path, session_dir)
                logger.info("Post-processing complete for session %s", session_id)
            except Exception as exc:
                logger.error(
                    "Post-processing failed for session %s: %s", session_id, exc
                )
            finally:
                self._queue.task_done()

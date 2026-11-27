"""Background async job runner with concurrency limit and cancellation."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from web_scraper.core.engine import ScrapeEngine
from web_scraper.storage.db import ScraperDB


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobManager:
    """Manages background scraping tasks backed by ScraperDB."""

    def __init__(self, db: ScraperDB, max_concurrent: int = 3) -> None:
        self.db = db
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._cancelled: set[str] = set()

    def submit_job(self, job_id: str) -> None:
        """Schedule a job for asynchronous background execution."""
        task = asyncio.create_task(self._execute_job(job_id), name=f"scrape-job-{job_id}")
        self._tasks[job_id] = task
        task.add_done_callback(lambda _: self._cleanup_task(job_id))

    def _cleanup_task(self, job_id: str) -> None:
        self._tasks.pop(job_id, None)
        self._cancelled.discard(job_id)

    async def _execute_job(self, job_id: str) -> None:
        job = self.db.get_job(job_id)
        if job is None:
            return

        try:
            async with self._semaphore:
                if job_id in self._cancelled:
                    raise asyncio.CancelledError("Cancelled before start")

                self.db.update_job_status(job_id, "running", started_at=_now_iso())
                self.db.append_job_log(job_id, "INFO", f"Starting job '{job.name}' on {job.url}")

                engine = ScrapeEngine(
                    log_callback=lambda lvl, msg: self.db.append_job_log(job_id, lvl, msg),
                    cancel_check=lambda: job_id in self._cancelled,
                )
                result = await engine.run(job.config)

                self.db.save_job_items(job_id, result.item_records)
                self.db.update_job_status(
                    job_id,
                    "completed",
                    items_count=len(result.items),
                    pages_crawled=result.pages_crawled,
                    finished_at=_now_iso(),
                )
        except asyncio.CancelledError:
            self.db.append_job_log(job_id, "WARNING", "Job cancelled")
            self.db.update_job_status(
                job_id,
                "cancelled",
                finished_at=_now_iso(),
            )
        except Exception as exc:
            self.db.append_job_log(job_id, "ERROR", f"Job failed: {exc}")
            self.db.update_job_status(
                job_id,
                "failed",
                error_message=str(exc),
                finished_at=_now_iso(),
            )

    def cancel_job(self, job_id: str) -> bool:
        """Request cancellation of a pending or running job."""
        job = self.db.get_job(job_id)
        if job is None:
            return False

        self._cancelled.add(job_id)
        task = self._tasks.get(job_id)
        if task is not None and not task.done():
            task.cancel()
            return True

        if job.status in ("pending", "running"):
            self.db.append_job_log(job_id, "WARNING", "Job cancelled")
            self.db.update_job_status(job_id, "cancelled", finished_at=_now_iso())
            return True
        return False

    async def shutdown(self) -> None:
        """Cancel all active background scrape tasks cleanly."""
        tasks = list(self._tasks.values())
        for job_id in list(self._tasks.keys()):
            self._cancelled.add(job_id)
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

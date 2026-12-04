"""
Asynchronous Background Job Queue, Progress Reporting, Cancellation, and Audit History.

Prevents long-running drawing analysis, CAD generation, and Autodesk Inventor operations
from blocking the FastAPI event loop.
"""

import time
import uuid
import asyncio
import logging
from collections import deque
from typing import Any, Awaitable, Callable, Deque, Dict, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class JobRecord(BaseModel):
    job_id: str
    job_type: str
    status: str = "queued"  # queued | running | completed | failed | cancelled
    progress: int = 0
    stage: str = "queued"
    message: str = ""
    created_at: float = Field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class JobManager:
    """In-memory async job queue with cancellation, progress tracking, and audit log."""

    def __init__(self, max_audit_entries: int = 200):
        self._jobs: Dict[str, JobRecord] = {}
        self._tasks: Dict[str, asyncio.Task] = {}
        self._audit: Deque[Dict[str, Any]] = deque(maxlen=max_audit_entries)

    def record_audit(self, actor: str, action: str, target: str, status: str, detail: str = "") -> None:
        self._audit.appendleft({
            "timestamp": time.time(),
            "actor": actor,
            "action": action,
            "target": target,
            "status": status,
            "detail": detail,
        })

    def get_audit_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        return list(self._audit)[:limit]

    def get_job(self, job_id: str) -> Optional[JobRecord]:
        return self._jobs.get(job_id)

    def list_jobs(self, limit: int = 30) -> List[JobRecord]:
        jobs = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
        return jobs[:limit]

    def update_progress(self, job_id: str, progress: int, stage: str, message: str = "") -> None:
        job = self._jobs.get(job_id)
        if job:
            job.progress = max(0, min(100, progress))
            job.stage = stage
            if message:
                job.message = message

    def submit_job(
        self,
        job_type: str,
        coro_factory: Callable[[str], Awaitable[Dict[str, Any]]],
        timeout_seconds: float = 300.0,
    ) -> JobRecord:
        job_id = f"job_{uuid.uuid4().hex[:10]}"
        record = JobRecord(job_id=job_id, job_type=job_type, status="queued", message="Queued")
        self._jobs[job_id] = record
        self.record_audit("system", f"submit:{job_type}", job_id, "queued")

        async def _runner() -> None:
            record.status = "running"
            record.started_at = time.time()
            record.progress = 5
            record.stage = "running"
            try:
                res = await asyncio.wait_for(coro_factory(job_id), timeout=timeout_seconds)
                record.status = "completed"
                record.progress = 100
                record.stage = "completed"
                record.result = res
                record.message = "Completed successfully"
                self.record_audit("system", f"complete:{job_type}", job_id, "completed")
            except asyncio.CancelledError:
                record.status = "cancelled"
                record.stage = "cancelled"
                record.message = "Job cancelled by user"
                self.record_audit("user", f"cancel:{job_type}", job_id, "cancelled")
            except asyncio.TimeoutError:
                record.status = "failed"
                record.stage = "timeout"
                record.error = f"Timed out after {timeout_seconds}s"
                record.message = record.error
                self.record_audit("system", f"timeout:{job_type}", job_id, "failed", record.error)
            except Exception as exc:
                record.status = "failed"
                record.stage = "error"
                record.error = str(exc)
                record.message = f"Failed: {exc}"
                self.record_audit("system", f"error:{job_type}", job_id, "failed", str(exc))
            finally:
                record.finished_at = time.time()

        task = asyncio.create_task(_runner())
        self._tasks[job_id] = task
        return record

    def cancel_job(self, job_id: str) -> bool:
        task = self._tasks.get(job_id)
        job = self._jobs.get(job_id)
        if not job:
            return False
        if task and not task.done():
            task.cancel()
            job.status = "cancelled"
            job.stage = "cancelled"
            job.message = "Cancellation requested"
            return True
        return False


job_manager = JobManager()

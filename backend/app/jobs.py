"""In-memory download job registry.

Single-process, single-user friendly: jobs live in a dict guarded by a lock.
Each job owns a temp output directory under settings.data_dir; that directory is
removed when the result is delivered or when the TTL sweeper reaps an abandoned
job.
"""
import time
import uuid
import shutil
import logging
import threading
from pathlib import Path
from dataclasses import dataclass, field

from .config import settings

logger = logging.getLogger(__name__)


@dataclass
class Job:
    id: str
    out_dir: Path
    status: str = "running"        # running | done | error | cancelled
    percent: int = 0
    label: str = ""
    files: list = field(default_factory=list)
    zip_name: str | None = None
    cancelled: bool = False
    error: str | None = None
    created_at: float = field(default_factory=time.time)


class JobManager:
    def __init__(self, data_dir: str, ttl_minutes: int):
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_minutes * 60

    def create(self, zip_name: str | None = None) -> Job:
        job_id = uuid.uuid4().hex
        out_dir = self.data_dir / job_id
        out_dir.mkdir(parents=True, exist_ok=True)
        job = Job(id=job_id, out_dir=out_dir, zip_name=zip_name)
        with self._lock:
            self._jobs[job_id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def cancel(self, job_id: str) -> bool:
        job = self.get(job_id)
        if job and job.status == "running":
            job.cancelled = True
            logger.info(f"Cancellation requested for job {job_id}")
            return True
        return False

    def cleanup(self, job_id: str):
        job = self.get(job_id)
        if not job:
            return
        try:
            shutil.rmtree(job.out_dir, ignore_errors=True)
        finally:
            with self._lock:
                self._jobs.pop(job_id, None)
        logger.info(f"Cleaned up job {job_id}")

    def sweep(self):
        """Reap jobs older than the TTL (abandoned / never downloaded)."""
        now = time.time()
        stale = []
        with self._lock:
            for jid, job in self._jobs.items():
                if now - job.created_at > self.ttl_seconds:
                    stale.append(jid)
        for jid in stale:
            logger.info(f"GC stale job {jid}")
            self.cleanup(jid)


job_manager = JobManager(settings.data_dir, settings.job_ttl_minutes)

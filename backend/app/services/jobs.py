import threading
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Document, JobAttempt, ProcessingJob
from app.worker.celery_app import celery_app


def now() -> datetime:
    return datetime.now(timezone.utc)


def enqueue_document(db: Session, document: Document, force: bool = False) -> ProcessingJob:
    key = f"{document.tenant_id}:{document.id}:{document.sha256}" if not force else f"{document.tenant_id}:{document.id}:{document.sha256}:retry:{uuid.uuid4().hex}"
    existing = db.scalar(select(ProcessingJob).where(ProcessingJob.idempotency_key == key))
    if existing and existing.state in {"queued", "processing", "succeeded"}:
        return existing
    job = ProcessingJob(id=str(uuid.uuid4()), tenant_id=document.tenant_id, document_id=document.id, idempotency_key=key)
    db.add(job)
    db.commit()
    db.refresh(job)
    settings = get_settings()
    if settings.tasks_mode == "celery":
        celery_app.send_task("document_intelligence.process_document", args=[job.id], task_id=job.id)
    else:
        from app.worker.tasks import run_job

        threading.Thread(target=run_job, args=(job.id,), name=f"inline-job-{job.id[:8]}", daemon=True).start()
    return job


def create_attempt(db: Session, job: ProcessingJob) -> JobAttempt:
    job.attempt_count += 1
    job.state = "processing"
    job.stage = "extracting"
    job.progress = 10
    job.started_at = now()
    attempt = JobAttempt(id=str(uuid.uuid4()), job_id=job.id, attempt_number=job.attempt_count, state="processing")
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt

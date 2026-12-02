import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, select

from app.core.config import get_settings
from app.db.models import Document, JobAttempt, ProcessingJob, ValidationFinding
from app.db.session import SessionLocal
from app.extraction.base import DocumentProcessingError
from app.extraction.openai_provider import provider_for
from app.extraction.processing import DocumentProcessor
from app.services.validation import validate_invoice

from .celery_app import celery_app


def now() -> datetime:
    return datetime.now(timezone.utc)


def execute_job(job_id: str) -> None:
    settings = get_settings()
    db = SessionLocal()
    try:
        job = db.get(ProcessingJob, job_id)
        if not job or job.state == "succeeded":
            return
        if job.state == "processing" and job.started_at and (now() - job.started_at).total_seconds() < settings.max_request_seconds:
            return
        job.attempt_count += 1
        job.state, job.stage, job.progress, job.started_at = "processing", "extracting", 10, now()
        attempt = JobAttempt(id=str(uuid.uuid4()), job_id=job.id, attempt_number=job.attempt_count, state="processing", started_at=now())
        db.add(attempt)
        db.commit()
        document = db.get(Document, job.document_id)
        if document is None:
            raise DocumentProcessingError("document no longer exists")
        current_document = document
        current_document.status = "processing"
        processor = DocumentProcessor(settings)
        artifact = processor.process(Path(settings.storage_dir) / current_document.stored_filename, current_document.extension)
        job.stage, job.progress = "extracting_structured_data", 65
        db.commit()
        provider = provider_for(settings)
        extraction = provider.extract(artifact)

        def duplicate_lookup(invoice_number: str, supplier: str | None) -> bool:
            query = select(Document).where(Document.tenant_id == current_document.tenant_id, Document.id != current_document.id)
            for other in db.scalars(query):
                data = other.extraction_json or {}
                if data.get("invoice_number", "").casefold() == invoice_number.casefold() and (not supplier or data.get("supplier_name", "").casefold() == supplier.casefold()):
                    return True
            return False

        summary = validate_invoice(extraction, duplicate_lookup)
        current_document.extracted_text = artifact.text
        current_document.extraction_json = extraction.model_dump(mode="json")
        current_document.validation_json = summary.model_dump(mode="json")
        current_document.search_text = " ".join(filter(None, [artifact.text, extraction.invoice_number, extraction.supplier_name, extraction.customer_name]))
        current_document.status = "review_required" if summary.manual_review else "completed"
        current_document.processing_error = None
        db.execute(delete(ValidationFinding).where(ValidationFinding.document_id == current_document.id))
        for finding in summary.findings:
            db.add(ValidationFinding(id=str(uuid.uuid4()), tenant_id=current_document.tenant_id, document_id=current_document.id, code=finding.code, field=finding.field, message=finding.message, severity=finding.severity, status="open", evidence=finding.evidence))
        attempt.state, attempt.finished_at = "succeeded", now()
        job.state, job.stage, job.progress, job.finished_at = "succeeded", "completed", 100, now()
        db.commit()
    except Exception as exc:
        db.rollback()
        job = db.get(ProcessingJob, job_id)
        if job:
            failed_attempt = db.scalar(select(JobAttempt).where(JobAttempt.job_id == job.id, JobAttempt.attempt_number == job.attempt_count))
            retryable = isinstance(exc, DocumentProcessingError) and exc.retryable
            if retryable and job.attempt_count < job.max_attempts:
                job.state, job.stage, job.last_error, job.next_retry_at = "retrying", "retry_backoff", str(exc), now()
                if failed_attempt:
                    failed_attempt.state, failed_attempt.error, failed_attempt.finished_at = "retrying", str(exc), now()
            else:
                job.state, job.stage, job.last_error, job.finished_at = ("dead_letter" if job.attempt_count >= job.max_attempts else "failed"), "failed", str(exc), now()
                document = db.get(Document, job.document_id)
                if document:
                    document.status, document.processing_error = "failed", str(exc)
                if failed_attempt:
                    failed_attempt.state, failed_attempt.error, failed_attempt.finished_at = "failed", str(exc), now()
            db.commit()
        raise
    finally:
        db.close()


def run_job(job_id: str) -> None:
    for retry_number in range(3):
        try:
            execute_job(job_id)
            return
        except DocumentProcessingError as exc:
            if not exc.retryable or retry_number == 2:
                return
            time.sleep(min(2**retry_number, 10))
        except Exception:
            return


@celery_app.task(bind=True, name="document_intelligence.process_document", max_retries=3, acks_late=True)
def process_document_task(self, job_id: str):
    try:
        execute_job(job_id)
    except DocumentProcessingError as exc:
        if exc.retryable:
            raise self.retry(exc=exc, countdown=min(300, 2 ** self.request.retries * 10))
        raise

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_actor, require_reviewer
from app.core.config import get_settings
from app.db.models import CorrectionAudit, Document, ProcessingJob, ValidationFinding
from app.db.session import get_db
from app.schemas.common import Page
from app.schemas.documents import CorrectionRequest, DocumentDetail, DocumentSummary, Finding, InvoiceExtraction, JobSummary, UploadItem, UploadResponse, ValidationSummary
from app.services.jobs import enqueue_document
from app.services.storage import LocalObjectStorage, UploadRejected
from app.services.validation import validate_invoice

router = APIRouter(prefix="/documents", tags=["documents"])


def findings_for(db: Session, document: Document) -> list[Finding]:
    return [Finding.model_validate(item, from_attributes=True) for item in db.scalars(select(ValidationFinding).where(ValidationFinding.document_id == document.id).order_by(ValidationFinding.created_at))]


def validation_for(db: Session, document: Document) -> ValidationSummary | None:
    if not document.validation_json:
        return None
    data = dict(document.validation_json)
    data["findings"] = [item.model_dump(mode="json") for item in findings_for(db, document)]
    return ValidationSummary.model_validate(data)


def extraction_for(document: Document) -> InvoiceExtraction | None:
    return InvoiceExtraction.model_validate(document.extraction_json) if document.extraction_json else None


def jobs_for(db: Session, document: Document) -> list[JobSummary]:
    return [JobSummary.model_validate(job, from_attributes=True) for job in db.scalars(select(ProcessingJob).where(ProcessingJob.document_id == document.id).order_by(ProcessingJob.created_at.desc()))]


def document_summary(db: Session, document: Document, score: float | None = None) -> DocumentSummary:
    return DocumentSummary(id=document.id, original_filename=document.original_filename, mime_type=document.mime_type, extension=document.extension, size_bytes=document.size_bytes, status=document.status, processing_error=document.processing_error, validation=validation_for(db, document), extraction=extraction_for(document), created_at=document.created_at, updated_at=document.updated_at, revision=document.revision, search_score=score)


def detail(db: Session, document: Document) -> DocumentDetail:
    corrections = []
    for item in db.scalars(select(CorrectionAudit).where(CorrectionAudit.document_id == document.id).order_by(CorrectionAudit.created_at.desc())):
        corrections.append({"id": item.id, "revision": item.revision, "user_id": item.user_id, "changes": item.changes, "reason": item.reason, "created_at": item.created_at})
    summary = document_summary(db, document)
    return DocumentDetail(**summary.model_dump(), extracted_text=document.extracted_text, jobs=jobs_for(db, document), corrections=corrections)


@router.post("", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
def upload_documents(files: Annotated[list[UploadFile], File(min_length=1, max_length=20)], db: Session = Depends(get_db), actor: Actor = Depends(get_actor)) -> UploadResponse:
    storage = LocalObjectStorage(get_settings())
    created: list[UploadItem] = []
    for upload in files:
        try:
            original, stored, size, sha256 = storage.save(upload)
        except UploadRejected as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        extension = "." + original.rsplit(".", 1)[-1].lower() if "." in original else ""
        document = Document(id=str(uuid.uuid4()), tenant_id=actor.tenant_id, uploaded_by=actor.user_id, original_filename=original, stored_filename=stored, mime_type=upload.content_type or "application/octet-stream", extension=extension, sha256=sha256, size_bytes=size)
        db.add(document)
        db.flush()
        job = enqueue_document(db, document)
        created.append(UploadItem(document_id=document.id, job_id=job.id, filename=original, status=job.state))
    db.commit()
    return UploadResponse(documents=created)


@router.get("", response_model=Page[DocumentSummary])
def list_documents(query: str | None = Query(default=None, max_length=200), status_filter: str | None = Query(default=None, alias="status", max_length=32), limit: int = Query(default=25, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db), actor: Actor = Depends(get_actor)) -> Page[DocumentSummary]:
    base = select(Document).where(Document.tenant_id == actor.tenant_id)
    if status_filter:
        base = base.where(Document.status == status_filter)
    search_mode = "local-like"
    if query:
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            # Keep lexical search in PostgreSQL's indexed full-text path. A future
            # embedding provider belongs behind the separate semantic-search port.
            full_text = func.to_tsvector("simple", Document.search_text).op("@@")(
                func.plainto_tsquery("simple", query)
            )
            base = base.where(or_(Document.original_filename.ilike(f"%{query}%"), full_text))
            search_mode = "postgresql-full-text"
        else:
            pattern = f"%{query}%"
            base = base.where(or_(Document.original_filename.ilike(pattern), Document.search_text.ilike(pattern)))
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    documents = list(db.scalars(base.order_by(Document.created_at.desc()).offset(offset).limit(limit)))
    return Page(items=[document_summary(db, item) for item in documents], limit=limit, offset=offset, total=total, search_mode=search_mode)


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)) -> DocumentDetail:
    document = db.scalar(select(Document).where(Document.id == document_id, Document.tenant_id == actor.tenant_id))
    if not document:
        raise HTTPException(status_code=404, detail="document not found")
    return detail(db, document)


@router.get("/{document_id}/result", response_model=DocumentDetail)
def get_result(document_id: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)) -> DocumentDetail:
    return get_document(document_id, db, actor)


@router.post("/{document_id}/corrections", response_model=DocumentDetail)
def correct_document(document_id: str, payload: CorrectionRequest, db: Session = Depends(get_db), actor: Actor = Depends(require_reviewer)) -> DocumentDetail:
    document = db.scalar(select(Document).where(Document.id == document_id, Document.tenant_id == actor.tenant_id).with_for_update())
    if not document or not document.extraction_json:
        raise HTTPException(status_code=404, detail="completed extraction not found")
    changes = payload.changes.model_dump(exclude_unset=True, mode="json")
    before = dict(document.extraction_json)
    after = {**before, **changes}
    try:
        extraction = InvoiceExtraction.model_validate(after)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="correction does not satisfy extraction schema") from exc

    def duplicate_lookup(invoice_number: str, supplier: str | None) -> bool:
        for other in db.scalars(select(Document).where(Document.tenant_id == actor.tenant_id, Document.id != document.id)):
            data = other.extraction_json or {}
            if data.get("invoice_number", "").casefold() == invoice_number.casefold() and (not supplier or data.get("supplier_name", "").casefold() == supplier.casefold()):
                return True
        return False

    summary = validate_invoice(extraction, duplicate_lookup)
    document.revision += 1
    document.extraction_json = extraction.model_dump(mode="json")
    document.validation_json = summary.model_dump(mode="json")
    document.status = "review_required" if summary.manual_review else "completed"
    db.add(CorrectionAudit(id=str(uuid.uuid4()), tenant_id=actor.tenant_id, document_id=document.id, user_id=actor.user_id, revision=document.revision, changes=changes, before_json=before, after_json=document.extraction_json, reason=payload.reason))
    db.execute(delete(ValidationFinding).where(ValidationFinding.document_id == document.id))
    for finding in summary.findings:
        db.add(ValidationFinding(id=str(uuid.uuid4()), tenant_id=actor.tenant_id, document_id=document.id, code=finding.code, field=finding.field, message=finding.message, severity=finding.severity, evidence=finding.evidence))
    db.commit()
    db.refresh(document)
    return detail(db, document)


@router.post("/{document_id}/reprocess", response_model=JobSummary, status_code=status.HTTP_202_ACCEPTED)
def reprocess(document_id: str, db: Session = Depends(get_db), actor: Actor = Depends(require_reviewer)) -> JobSummary:
    document = db.scalar(select(Document).where(Document.id == document_id, Document.tenant_id == actor.tenant_id))
    if not document:
        raise HTTPException(status_code=404, detail="document not found")
    document.status = "queued"
    job = enqueue_document(db, document, force=True)
    db.commit()
    return JobSummary.model_validate(job, from_attributes=True)

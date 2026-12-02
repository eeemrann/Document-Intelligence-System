from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SourceSpan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page: int | None = Field(default=None, ge=1)
    sheet: str | None = None
    start: int | None = Field(default=None, ge=0)
    end: int | None = Field(default=None, ge=0)
    text: str = Field(max_length=2000)


class LineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str | None = Field(default=None, max_length=1000)
    quantity: float | None = Field(default=None, ge=0)
    unit_price: float | None = Field(default=None, ge=0)
    amount: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    provenance: list[SourceSpan] = Field(default_factory=list)


class InvoiceExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_number: str | None = Field(default=None, max_length=200)
    invoice_date: str | None = Field(default=None, max_length=40)
    supplier_name: str | None = Field(default=None, max_length=500)
    customer_name: str | None = Field(default=None, max_length=500)
    subtotal: float | None = Field(default=None, ge=0)
    tax: float | None = Field(default=None, ge=0)
    total: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    line_items: list[LineItem] = Field(default_factory=list)
    confidence: dict[str, float] = Field(default_factory=dict)
    provenance: dict[str, list[SourceSpan]] = Field(default_factory=dict)
    uncertainty: list[str] = Field(default_factory=list)
    provider: str = "deterministic"
    provider_version: str = "1"
    prompt_version: str | None = None

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else value


class Finding(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str | None = None
    code: str
    field: str | None = None
    message: str
    severity: Literal["info", "warning", "error", "critical"]
    status: Literal["open", "resolved"] = "open"
    evidence: dict[str, Any] | None = None


class ValidationSummary(BaseModel):
    valid: bool
    manual_review: bool
    findings: list[Finding] = Field(default_factory=list)


class JobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    state: str
    stage: str
    progress: int
    attempt_count: int
    max_attempts: int
    last_error: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class DocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    original_filename: str
    mime_type: str
    extension: str
    size_bytes: int
    status: str
    processing_error: str | None = None
    validation: ValidationSummary | None = None
    extraction: InvoiceExtraction | None = None
    created_at: datetime
    updated_at: datetime
    revision: int = 1
    search_score: float | None = None


class DocumentDetail(DocumentSummary):
    extracted_text: str = ""
    jobs: list[JobSummary] = Field(default_factory=list)
    corrections: list[dict[str, Any]] = Field(default_factory=list)


class CorrectionChanges(BaseModel):
    """Typed, allow-listed reviewer edits; arbitrary JSON cannot reach storage."""

    model_config = ConfigDict(extra="forbid")
    invoice_number: str | None = Field(default=None, max_length=200)
    invoice_date: str | None = Field(default=None, max_length=40)
    supplier_name: str | None = Field(default=None, max_length=500)
    customer_name: str | None = Field(default=None, max_length=500)
    subtotal: float | None = Field(default=None, ge=0)
    tax: float | None = Field(default=None, ge=0)
    total: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    line_items: list[LineItem] | None = None

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else value


class CorrectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    changes: CorrectionChanges
    reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def require_change(self) -> "CorrectionRequest":
        if not self.changes.model_dump(exclude_unset=True):
            raise ValueError("at least one correction field is required")
        return self


class UploadItem(BaseModel):
    document_id: str
    job_id: str
    filename: str
    status: str


class UploadResponse(BaseModel):
    documents: list[UploadItem]

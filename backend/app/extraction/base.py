from dataclasses import dataclass, field
from typing import Protocol

from app.schemas.documents import InvoiceExtraction


@dataclass
class ProcessingArtifact:
    text: str
    rows: list[dict[str, object]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    pages: int = 0
    sheets: int = 0


class ExtractionProvider(Protocol):
    name: str

    def extract(self, artifact: ProcessingArtifact) -> InvoiceExtraction:
        ...


class DocumentProcessingError(RuntimeError):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable

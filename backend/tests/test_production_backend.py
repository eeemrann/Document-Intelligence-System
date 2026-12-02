import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.extraction.base import DocumentProcessingError, ProcessingArtifact
from app.extraction.deterministic import DeterministicProvider
from app.extraction.processing import DocumentProcessor
from app.main import app
from app.schemas.documents import InvoiceExtraction, LineItem
from app.services.validation import validate_invoice

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_settings_fail_fast_for_production():
    with pytest.raises(ValueError, match="PostgreSQL"):
        Settings(app_profile="production", app_env="production", database_url="sqlite:///bad.db")


def test_deterministic_provider_preserves_uncertainty():
    settings = Settings()
    result = DeterministicProvider(settings).extract(ProcessingArtifact("Total: USD 10.00\nDate: 2026-01-01", warnings=["scan quality low"]))
    assert result.total == 10
    assert result.invoice_number is None
    assert "scan quality low" in result.uncertainty
    assert result.provenance["total"][0].text == "Total: USD 10.00"


def test_validation_catches_arithmetic_duplicate_shape():
    result = InvoiceExtraction(invoice_number="INV-1", invoice_date="2026-01-01", supplier_name="Supplier", subtotal=100, tax=10, total=120, currency="USD", line_items=[LineItem(description="A", quantity=2, unit_price=40, amount=70)])
    summary = validate_invoice(result, lambda invoice, supplier: True)
    codes = {item.code for item in summary.findings}
    assert summary.manual_review
    assert {"amount_inconsistency", "line_item_inconsistency", "line_item_total_mismatch", "duplicate_invoice"}.issubset(codes)


def test_api_contract_upload_background_review_and_error_paths(client):
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    invalid = client.post("/api/v1/documents", files={"files": ("bad.exe", b"MZ", "application/octet-stream")})
    assert invalid.status_code == 415
    upload = client.post("/api/v1/documents", files={"files": ("invoice.csv", b"Invoice Number,Supplier,Invoice Date,Description,Quantity,Unit Price,Amount,Subtotal,Tax,Total\nINV-API,Acme,2026-01-01,Widget,1,10,10,10,2,12\n", "text/csv")})
    assert upload.status_code == 202
    document_id = upload.json()["documents"][0]["document_id"]
    for _ in range(50):
        detail = client.get(f"/api/v1/documents/{document_id}").json()
        if detail["status"] in {"completed", "review_required", "failed"}:
            break
        time.sleep(0.05)
    assert detail["status"] == "completed"
    assert detail["extraction"]["invoice_number"] == "INV-API"
    assert detail["validation"]["valid"] is True
    correction = client.post(f"/api/v1/documents/{document_id}/corrections", json={"changes": {"total": 13}, "reason": "review test"})
    assert correction.status_code == 200
    assert correction.json()["revision"] == 2
    assert correction.json()["validation"]["manual_review"] is True
    history = client.get(f"/api/v1/documents/{document_id}").json()
    assert len(history["corrections"]) == 1
    assert client.get("/api/v1/documents?status=completed").status_code == 200
    assert client.get("/api/v1/documents/not-found").status_code == 404


def test_xlsx_adapter_reads_multiple_sheets_and_rejects_corrupt_input():
    processor = DocumentProcessor(Settings())
    artifact = processor.process(ROOT / "fixtures" / "sample_invoice.xlsx", ".xlsx")
    assert artifact.sheets == 2
    assert any(row.get("invoice_number") == "INV-XL-1" for row in artifact.rows)
    with pytest.raises(DocumentProcessingError, match="corrupt"):
        processor.process(ROOT / "fixtures" / "corrupt.xlsx", ".xlsx")


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler is optional")
def test_pdf_adapter_extracts_digital_text():
    artifact = DocumentProcessor(Settings()).process(ROOT / "fixtures" / "sample_invoice.pdf", ".pdf")
    assert artifact.pages == 1
    assert "INV-PDF-1" in artifact.text


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract is optional")
def test_image_adapter_runs_ocr():
    artifact = DocumentProcessor(Settings()).process(ROOT / "fixtures" / "sample_invoice.png", ".png")
    assert "INV-IMG-1" in artifact.text

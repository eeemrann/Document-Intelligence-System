#!/usr/bin/env python3
"""Measure the production provider boundary over deterministic fixtures."""
import json
import platform
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import Settings
from app.extraction.openai_provider import provider_for
from app.extraction.processing import DocumentProcessingError, DocumentProcessor
from app.services.validation import validate_invoice


def main() -> None:
    settings = Settings()
    processor = DocumentProcessor(settings)
    provider = provider_for(settings)
    fixtures = [ROOT / "fixtures" / name for name in ("sample_invoice.csv", "sample_invoice.pdf", "sample_invoice.png", "sample_invoice.xlsx", "corrupt.xlsx")]
    expected = {"sample_invoice.csv": {"invoice_number": "INV-1001", "supplier_name": "Acme Office Supplies", "total": 180.0, "currency": "USD"}, "sample_invoice.pdf": {"invoice_number": "INV-PDF-1"}, "sample_invoice.png": {"invoice_number": "INV-IMG-1"}, "sample_invoice.xlsx": {"invoice_number": "INV-XL-1"}}
    output = []
    started = time.perf_counter()
    for path in fixtures:
        item = {"file": path.name}
        try:
            artifact = processor.process(path, path.suffix.lower())
            extraction = provider.extract(artifact)
            summary = validate_invoice(extraction)
            checks = {key: extraction.model_dump().get(key) == value for key, value in expected.get(path.name, {}).items()}
            item.update({"status": "completed", "manual_review": summary.manual_review, "field_checks": checks, "extraction": extraction.model_dump(mode="json")})
        except (DocumentProcessingError, ValueError, zipfile.BadZipFile) as exc:
            item.update({"status": "failed", "error": str(exc)})
        output.append(item)
    completed = sum(item["status"] == "completed" for item in output)
    failed = sum(item["status"] == "failed" for item in output)
    checks = [value for item in output for value in item.get("field_checks", {}).values()]
    print(json.dumps({"python": platform.python_version(), "provider": provider.name, "files": output, "exact_field_accuracy": sum(checks) / len(checks) if checks else 0, "success_rate": completed / len(output), "failure_rate": failed / len(output), "manual_review_count": sum(item.get("manual_review", False) for item in output), "processing_ms": round((time.perf_counter() - started) * 1000, 2)}, indent=2))


if __name__ == "__main__":
    main()

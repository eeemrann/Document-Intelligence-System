#!/usr/bin/env python3
"""Run a deterministic showcase against the production FastAPI package.

This uses the documented local profile and TestClient, so it needs no Redis,
PostgreSQL, browser, or paid model. It exercises the real versioned API,
background boundary, validation result, search, and typed correction flow.
"""
import json
import os
import tempfile
import time
from pathlib import Path
import sys


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "backend"))
    with tempfile.TemporaryDirectory(prefix="dis-showcase-") as temp:
        temp_path = Path(temp)
        os.environ.update(
            {
                "APP_ENV": "local",
                "APP_PROFILE": "local",
                "TASKS_MODE": "inline",
                "DATABASE_URL": f"sqlite:///{temp_path / 'showcase.db'}",
                "STORAGE_DIR": str(temp_path / "uploads"),
            }
        )
        from fastapi.testclient import TestClient

        from app.main import app

        with TestClient(app) as client:
            response = client.post(
                "/api/v1/documents",
                files={"files": ("sample_invoice.csv", (root / "fixtures/sample_invoice.csv").read_bytes(), "text/csv")},
            )
            response.raise_for_status()
            document_id = response.json()["documents"][0]["document_id"]
            detail: dict = {}
            for _ in range(80):
                detail = client.get(f"/api/v1/documents/{document_id}").json()
                if detail.get("status") in {"completed", "review_required", "failed"}:
                    break
                time.sleep(0.05)
            assert detail["status"] == "completed", detail
            searched = client.get("/api/v1/documents?query=Acme").json()
            corrected = client.post(
                f"/api/v1/documents/{document_id}/corrections",
                json={"changes": {"total": 181.0}, "reason": "Showcase reviewer correction"},
            )
            corrected.raise_for_status()
            print(json.dumps({"status": detail["status"], "invoice_number": detail["extraction"]["invoice_number"], "search_matches": searched["total"], "revision_after_correction": corrected.json()["revision"]}, indent=2))


if __name__ == "__main__":
    main()

# Architecture and operational notes

## Processing lifecycle

1. The upload handler validates the extension, magic bytes, size, and optional malware scan, writes original bytes through the storage adapter, creates a tenant-scoped `documents` row, and creates an idempotent `processing_jobs` row.
2. Production Celery workers claim the Redis-backed task and persist attempt/progress state. Retryable subprocess failures use bounded exponential backoff; exhausted jobs become `dead_letter` and can be manually reprocessed. Local mode uses a daemon thread only as an explicit fallback.
3. The type adapter extracts text and warnings. PDF text uses `pdftotext`; empty PDFs are rasterized page-by-page and sent to Tesseract. CSV is parsed with the standard library. XLSX uses a bounded XML reader. XLS uses LibreOffice conversion when available.
4. The extraction provider interface supports the deterministic local provider and optional OpenAI structured output. Every result is parsed into the strict Pydantic invoice schema, retains confidence/provenance/uncertainty, and is revalidated before persistence.
5. The result, extracted text, findings, search text, and job state are stored transactionally. PostgreSQL uses a GIN `to_tsvector` index; SQLite local mode uses a LIKE fallback. Semantic search is a separate embedding/vector provider port and is not faked by lexical matching.
6. The React review workspace polls persisted status, shows source spans/confidence/findings/line items, and submits typed corrections that increment a revision and append immutable before/after audit history.

## Scale boundary

The processor does not load a PDF page image into memory after OCR; each rasterized page is processed and deleted. Page, sheet, byte, and subprocess-time limits are configurable. The production boundary is a horizontally scalable Celery worker pool backed by PostgreSQL/Redis and a shared object store. Filesystem storage and the inline thread are local-only conveniences.

## Error handling

Malformed files become failed jobs with a machine-readable error, while valid files with missing data complete and carry `manual_review: true`. This distinction lets operations retry infrastructure failures without hiding extraction uncertainty.

The React review workspace uses the same versioned API as an external client: upload progress is reported by the browser, status is polled from persisted document state, and detail review shows validation issues, source text, line items, job attempts, and correction history.

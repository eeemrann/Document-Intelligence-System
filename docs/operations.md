# Production operations runbook

## Observability

The API emits JSON logs with timestamps, level, request ID, route, and duration. Add OpenTelemetry traces and Prometheus metrics before launch: request latency/error rate, upload rejection counts, queue depth, job age, retry/dead-letter counts, OCR duration, per-provider latency, extraction review rate, storage bytes, and database pool saturation.

## Scaling

Scale API replicas independently from Celery workers. Use separate OCR/conversion queues, autoscale from queue age, cap concurrency by CPU/RAM, and keep `worker_prefetch_multiplier=1`. PostgreSQL needs connection pooling, statement timeouts, vacuum/auto-analyze, and tenant-aware indexes. Redis needs persistence, memory limits, eviction policy review, and HA appropriate to the SLA.

## Backups and disaster recovery

Back up PostgreSQL with encrypted PITR/WAL and test restores. Version object storage and replicate it across the required region(s). Back up Redis only for operational recovery; jobs must be reconstructible from PostgreSQL state and idempotency keys. Define RPO/RTO, region failover, key recovery, and a manual dead-letter replay procedure.

## Failure handling

`failed` means a terminal document failure; `retrying` means Celery will retry; `dead_letter` means attempts are exhausted and a reviewer/operator must call `/reprocess`. Corrupt input should not be retried indefinitely. Infrastructure timeouts are retryable with exponential backoff. Inspect `processing_jobs`, `job_attempts`, and `validation_findings` when triaging.

## Deployment checklist

1. Supply production `.env` through a secret manager.
2. Run the migration job and verify `/api/v1/health/ready`.
3. Verify scanner, object-storage, database backup, Redis, and worker connectivity.
4. Upload a canary document from each supported format.
5. Verify tenant isolation, correction audit, dead-letter retry, metrics, alerts, and restore evidence.

# Security, privacy, and compliance checklist

## Threat model

Assets are uploaded business documents, extracted invoice data, source text, credentials, and audit history. Threats include malicious files, decompression bombs, path traversal, prompt injection, cross-tenant reads, unauthorized corrections, credential leakage, oversized uploads, job replay, and accidental retention.

Controls in this repository:

- UUID object names and normalized filenames; no user-controlled path is used as storage location.
- Extension plus magic-byte validation, size limits, PDF page/XLSX sheet limits, subprocess timeouts, and a ClamAV scanner hook.
- Pydantic `extra=forbid` extraction/correction contracts; model output is parsed, validated, and arithmetic-checked before persistence.
- JWT mode, tenant/user identity claims, reviewer-role checks, tenant predicates on document/job/finding/audit access.
- Structured request IDs and problem responses that avoid returning stack traces or source bytes.
- Secrets only through environment/secret-manager injection; `.env` is ignored.

## Required production controls

- Put the API behind TLS, a WAF/API gateway, rate limits, request-body limits, and an OIDC provider. Rotate JWT signing keys and use a JWKS-based verifier.
- Run conversion/OCR workers with a read-only root filesystem, CPU/memory/time limits, no network egress, and separate unprivileged identities.
- Replace local filesystem storage with S3/GCS/Azure Blob using server-side encryption, private buckets, signed access, lifecycle policies, and object versioning.
- Enable ClamAV or a managed malware scanner before making documents visible to workers.
- Redact PII in logs. Never log source text, tokens, documents, or model prompts containing customer data.
- Encrypt PostgreSQL at rest and in transit, restrict network security groups, and manage credentials through a secret manager.

## Privacy and retention

Default retention is 90 days but must be set to the business/legal policy. Implement a scheduled deletion job that removes source objects, extracted text, audit payloads, and search rows together, subject to legal holds. Document data residency, subprocess/model-provider transfer, DPA/SCC requirements, data-subject access/deletion, and customer-specific retention before launch.

## Compliance checklist

Map the deployment to applicable GDPR/UK GDPR, CCPA/CPRA, SOC 2, ISO 27001, PCI DSS (if payment data appears), and regional data-residency requirements. Obtain security review, DPIA, vendor review for any LLM, penetration test, backup restore evidence, access review, incident runbook, and model/AI disclosure approval.

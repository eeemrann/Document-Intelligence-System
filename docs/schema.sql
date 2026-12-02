-- PostgreSQL schema reference for reviewers.
-- The executable source of truth is the Alembic migration in
-- backend/alembic/versions/0001_initial.py. Keep this reference synchronized
-- with migration changes.

CREATE TABLE tenants (
  id varchar(64) PRIMARY KEY,
  name varchar(200) NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE users (
  id varchar(64) PRIMARY KEY,
  tenant_id varchar(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  email varchar(320) NOT NULL,
  role varchar(32) NOT NULL,
  active boolean NOT NULL,
  created_at timestamptz NOT NULL,
  UNIQUE (tenant_id, email)
);

CREATE TABLE documents (
  id varchar(36) PRIMARY KEY,
  tenant_id varchar(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  uploaded_by varchar(64) NOT NULL REFERENCES users(id),
  original_filename varchar(255) NOT NULL,
  stored_filename varchar(100) NOT NULL UNIQUE,
  mime_type varchar(120) NOT NULL,
  extension varchar(12) NOT NULL,
  sha256 varchar(64) NOT NULL,
  size_bytes integer NOT NULL,
  status varchar(32) NOT NULL,
  processing_error text,
  extracted_text text NOT NULL,
  extraction_json jsonb,
  validation_json jsonb,
  search_text text NOT NULL,
  revision integer NOT NULL,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL
);

CREATE TABLE processing_jobs (
  id varchar(36) PRIMARY KEY,
  tenant_id varchar(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  document_id varchar(36) NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  state varchar(32) NOT NULL,
  stage varchar(64) NOT NULL,
  progress integer NOT NULL,
  attempt_count integer NOT NULL,
  max_attempts integer NOT NULL,
  idempotency_key varchar(160) NOT NULL UNIQUE,
  last_error text,
  next_retry_at timestamptz,
  created_at timestamptz NOT NULL,
  started_at timestamptz,
  finished_at timestamptz
);

CREATE TABLE job_attempts (
  id varchar(36) PRIMARY KEY,
  job_id varchar(36) NOT NULL REFERENCES processing_jobs(id) ON DELETE CASCADE,
  attempt_number integer NOT NULL,
  state varchar(32) NOT NULL,
  error text,
  started_at timestamptz NOT NULL,
  finished_at timestamptz,
  UNIQUE (job_id, attempt_number)
);

CREATE TABLE validation_findings (
  id varchar(36) PRIMARY KEY,
  tenant_id varchar(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  document_id varchar(36) NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  code varchar(80) NOT NULL,
  field varchar(120),
  message text NOT NULL,
  severity varchar(16) NOT NULL,
  status varchar(16) NOT NULL,
  evidence jsonb,
  created_at timestamptz NOT NULL,
  resolved_at timestamptz,
  resolved_by varchar(64)
);

CREATE TABLE correction_audits (
  id varchar(36) PRIMARY KEY,
  tenant_id varchar(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  document_id varchar(36) NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  user_id varchar(64) NOT NULL REFERENCES users(id),
  revision integer NOT NULL,
  changes jsonb NOT NULL,
  before_json jsonb NOT NULL,
  after_json jsonb NOT NULL,
  reason varchar(500),
  created_at timestamptz NOT NULL
);

CREATE INDEX ix_documents_tenant_status_created ON documents (tenant_id, status, created_at);
CREATE INDEX ix_documents_tenant_sha ON documents (tenant_id, sha256);
CREATE INDEX ix_jobs_tenant_state ON processing_jobs (tenant_id, state);
CREATE INDEX ix_findings_tenant_document ON validation_findings (tenant_id, document_id);
CREATE INDEX ix_audits_tenant_document ON correction_audits (tenant_id, document_id);
CREATE INDEX ix_documents_search_text_gin ON documents USING gin (to_tsvector('simple', search_text));

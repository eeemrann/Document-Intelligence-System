"""initial tenant-safe document intelligence schema"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("tenants", sa.Column("id", sa.String(64), primary_key=True), sa.Column("name", sa.String(200), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("users", sa.Column("id", sa.String(64), primary_key=True), sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False), sa.Column("email", sa.String(320), nullable=False), sa.Column("role", sa.String(32), nullable=False), sa.Column("active", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("tenant_id", "email", name="uq_user_tenant_email"))
    op.create_index("ix_users_tenant_id", "users", ["tenant_id"])
    op.create_table("documents", sa.Column("id", sa.String(36), primary_key=True), sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False), sa.Column("uploaded_by", sa.String(64), sa.ForeignKey("users.id"), nullable=False), sa.Column("original_filename", sa.String(255), nullable=False), sa.Column("stored_filename", sa.String(100), nullable=False, unique=True), sa.Column("mime_type", sa.String(120), nullable=False), sa.Column("extension", sa.String(12), nullable=False), sa.Column("sha256", sa.String(64), nullable=False), sa.Column("size_bytes", sa.Integer(), nullable=False), sa.Column("status", sa.String(32), nullable=False), sa.Column("processing_error", sa.Text()), sa.Column("extracted_text", sa.Text(), nullable=False), sa.Column("extraction_json", sa.JSON()), sa.Column("validation_json", sa.JSON()), sa.Column("search_text", sa.Text(), nullable=False), sa.Column("revision", sa.Integer(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_documents_tenant_id", "documents", ["tenant_id"])
    op.create_index("ix_documents_status", "documents", ["status"])
    op.create_index("ix_documents_created_at", "documents", ["created_at"])
    op.create_index("ix_documents_tenant_sha", "documents", ["tenant_id", "sha256"])
    op.create_index("ix_documents_tenant_status_created", "documents", ["tenant_id", "status", "created_at"])
    op.create_table("processing_jobs", sa.Column("id", sa.String(36), primary_key=True), sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False), sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False), sa.Column("state", sa.String(32), nullable=False), sa.Column("stage", sa.String(64), nullable=False), sa.Column("progress", sa.Integer(), nullable=False), sa.Column("attempt_count", sa.Integer(), nullable=False), sa.Column("max_attempts", sa.Integer(), nullable=False), sa.Column("idempotency_key", sa.String(160), unique=True, nullable=False), sa.Column("last_error", sa.Text()), sa.Column("next_retry_at", sa.DateTime(timezone=True)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("finished_at", sa.DateTime(timezone=True)))
    op.create_index("ix_processing_jobs_tenant_id", "processing_jobs", ["tenant_id"])
    op.create_index("ix_processing_jobs_document_id", "processing_jobs", ["document_id"])
    op.create_index("ix_processing_jobs_state", "processing_jobs", ["state"])
    op.create_table("job_attempts", sa.Column("id", sa.String(36), primary_key=True), sa.Column("job_id", sa.String(36), sa.ForeignKey("processing_jobs.id", ondelete="CASCADE"), nullable=False), sa.Column("attempt_number", sa.Integer(), nullable=False), sa.Column("state", sa.String(32), nullable=False), sa.Column("error", sa.Text()), sa.Column("started_at", sa.DateTime(timezone=True), nullable=False), sa.Column("finished_at", sa.DateTime(timezone=True)), sa.UniqueConstraint("job_id", "attempt_number", name="uq_job_attempt_number"))
    op.create_index("ix_job_attempts_job_id", "job_attempts", ["job_id"])
    op.create_table("validation_findings", sa.Column("id", sa.String(36), primary_key=True), sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False), sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False), sa.Column("code", sa.String(80), nullable=False), sa.Column("field", sa.String(120)), sa.Column("message", sa.Text(), nullable=False), sa.Column("severity", sa.String(16), nullable=False), sa.Column("status", sa.String(16), nullable=False), sa.Column("evidence", sa.JSON()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("resolved_at", sa.DateTime(timezone=True)), sa.Column("resolved_by", sa.String(64)))
    op.create_index("ix_validation_findings_tenant_id", "validation_findings", ["tenant_id"])
    op.create_index("ix_validation_findings_document_id", "validation_findings", ["document_id"])
    op.create_table("correction_audits", sa.Column("id", sa.String(36), primary_key=True), sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False), sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False), sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False), sa.Column("revision", sa.Integer(), nullable=False), sa.Column("changes", sa.JSON(), nullable=False), sa.Column("before_json", sa.JSON(), nullable=False), sa.Column("after_json", sa.JSON(), nullable=False), sa.Column("reason", sa.String(500)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_correction_audits_tenant_id", "correction_audits", ["tenant_id"])
    op.create_index("ix_correction_audits_document_id", "correction_audits", ["document_id"])
    # PostgreSQL production search index; the local profile uses indexed LIKE fallback.
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE INDEX IF NOT EXISTS ix_documents_search_text_gin ON documents USING gin (to_tsvector('simple', search_text))")


def downgrade() -> None:
    op.drop_index("ix_correction_audits_document_id", table_name="correction_audits")
    op.drop_index("ix_correction_audits_tenant_id", table_name="correction_audits")
    op.drop_table("correction_audits")
    op.drop_index("ix_validation_findings_document_id", table_name="validation_findings")
    op.drop_index("ix_validation_findings_tenant_id", table_name="validation_findings")
    op.drop_table("validation_findings")
    op.drop_index("ix_job_attempts_job_id", table_name="job_attempts")
    op.drop_table("job_attempts")
    op.drop_index("ix_processing_jobs_state", table_name="processing_jobs")
    op.drop_index("ix_processing_jobs_document_id", table_name="processing_jobs")
    op.drop_index("ix_processing_jobs_tenant_id", table_name="processing_jobs")
    op.drop_table("processing_jobs")
    op.drop_index("ix_documents_tenant_status_created", table_name="documents")
    op.drop_index("ix_documents_tenant_sha", table_name="documents")
    op.drop_index("ix_documents_created_at", table_name="documents")
    op.drop_index("ix_documents_status", table_name="documents")
    op.drop_index("ix_documents_tenant_id", table_name="documents")
    op.drop_table("documents")
    op.drop_index("ix_users_tenant_id", table_name="users")
    op.drop_table("users")
    op.drop_table("tenants")

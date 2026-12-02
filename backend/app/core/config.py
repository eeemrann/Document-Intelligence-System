from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Document Intelligence API"
    app_env: Literal["local", "staging", "production"] = "local"
    app_profile: Literal["local", "production"] = "local"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./data/local.db"
    redis_url: str = "redis://localhost:6379/0"
    tasks_mode: Literal["inline", "celery"] = "inline"
    storage_dir: str = "./data/uploads"
    max_upload_bytes: int = Field(default=50 * 1024 * 1024, ge=1024, le=1024 * 1024 * 1024)
    max_pdf_pages: int = Field(default=1000, ge=1, le=10000)
    max_sheets: int = Field(default=100, ge=1, le=1000)
    max_request_seconds: int = Field(default=900, ge=30, le=7200)
    # Keep the operator-friendly comma-separated .env format instead of
    # requiring JSON syntax for list-valued environment variables.
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5173", "http://localhost:8000"])
    auth_mode: Literal["local", "jwt"] = "local"
    jwt_secret: SecretStr | None = None
    jwt_algorithm: str = "HS256"
    extraction_provider: Literal["deterministic", "openai"] = "deterministic"
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4o-mini"
    prompt_version: str = "invoice-extraction-v1"
    malware_scanner: Literal["disabled", "clamav"] = "disabled"
    retention_days: int = Field(default=90, ge=1, le=3650)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item) for item in value]
        return []

    @model_validator(mode="after")
    def validate_profile(self) -> "Settings":
        if self.app_env == "production" or self.app_profile == "production":
            if not self.database_url.startswith("postgresql"):
                raise ValueError("production requires a PostgreSQL DATABASE_URL")
            if self.tasks_mode != "celery":
                raise ValueError("production requires TASKS_MODE=celery")
            if self.auth_mode != "jwt" or not self.jwt_secret or len(self.jwt_secret.get_secret_value()) < 32:
                raise ValueError("production requires AUTH_MODE=jwt and a JWT_SECRET of at least 32 characters")
            if self.extraction_provider == "openai" and not self.openai_api_key:
                raise ValueError("OpenAI extraction provider requires OPENAI_API_KEY")
            if self.malware_scanner != "clamav":
                raise ValueError("production requires MALWARE_SCANNER=clamav or an approved scanner adapter")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    total: int = Field(ge=0)
    search_mode: str = "postgresql-full-text"


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    checks: dict[str, str]

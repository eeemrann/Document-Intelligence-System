from dataclasses import dataclass
from typing import Protocol, Sequence


class EmbeddingProvider(Protocol):
    """Provider boundary for an approved embedding service or local model."""

    name: str
    version: str

    def embed(self, text: str) -> Sequence[float]:
        ...


@dataclass(frozen=True)
class SemanticHit:
    document_id: str
    score: float


class SemanticSearchProvider(Protocol):
    """Tenant-scoped semantic search boundary.

    Implementations must enforce tenant filtering and document that their
    vectors are stored and deleted according to the retention policy.
    """

    name: str

    def search(self, tenant_id: str, query: str, limit: int = 20) -> list[SemanticHit]:
        ...


class DisabledSemanticSearchProvider:
    """Explicit default so callers cannot mistake lexical search for vectors."""

    name = "disabled"

    def search(self, tenant_id: str, query: str, limit: int = 20) -> list[SemanticHit]:
        raise NotImplementedError("semantic search is disabled; configure an embedding/vector adapter")

"""Abstract Base Class interface for pluggable vector store implementations."""

from abc import ABC, abstractmethod
from typing import Any


class BaseVectorStore(ABC):
    """Abstract interface defining standard methods for indexing and similarity querying across vector backends."""

    @abstractmethod
    def add_documents(
        self,
        documents: list[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> None:
        """Indexes text passages, embeddings, and metadata into the vector database."""
        pass

    @abstractmethod
    def query(
        self,
        query_vector: list[float],
        top_k: int = 3,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Queries the vector index using a dense vector and returns top matching document passages."""
        pass

    @abstractmethod
    def delete(
        self,
        ids: list[str] | None = None,
        where: dict[str, Any] | None = None,
    ) -> None:
        """Deletes documents from the vector database by IDs or metadata filter."""
        pass


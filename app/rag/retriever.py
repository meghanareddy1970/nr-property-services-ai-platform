"""Retrieval service orchestrating query embedding, similarity search, and result context formatting."""

from typing import Any
from app.rag.config import RAGConfig
from app.rag.embeddings import EmbeddingService
from app.rag.vector_store.base import BaseVectorStore


class KnowledgeRetriever:
    """Production-ready retrieval service orchestrating query embedding, vector searching, and metadata filtering."""

    def __init__(
        self,
        vector_store: BaseVectorStore,
        embedding_service: EmbeddingService | None = None,
        config: RAGConfig | None = None,
    ) -> None:
        self.vector_store = vector_store
        self.config = config or RAGConfig()
        self.embedding_service = embedding_service or EmbeddingService(config=self.config)

    def retrieve(
        self,
        query: str,
        category: str | None = None,
        service_type: str | None = None,
        source_file: str | None = None,
        top_k: int | None = None,
        extra_filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Embeds query text, queries the vector store, and returns structured matching document contexts.

        Args:
            query: The user search query or question string.
            category: Optional category metadata filter (e.g. 'cancellation').
            service_type: Optional service_type metadata filter (e.g. 'Moving').
            source_file: Optional source_file metadata filter (e.g. 'cancellation_refund_policy.md').
            top_k: Optional number of results to retrieve (defaults to RAGConfig.top_k).
            extra_filters: Optional additional metadata key-value filters.

        Returns:
            List of structured dictionary objects with keys: 'text', 'metadata', 'score', 'chunk_id', 'distance'.
        """
        cleaned_query = query.strip() if query else ""
        if not cleaned_query:
            return []

        query_vector = self.embedding_service.embed_text(cleaned_query)
        if not query_vector:
            return []

        filters: dict[str, Any] = {}
        if category:
            filters["category"] = category
        if service_type:
            filters["service_type"] = service_type
        if source_file:
            filters["source_file"] = source_file
        if extra_filters:
            filters.update(extra_filters)

        k = top_k if top_k is not None else self.config.top_k

        results = self.vector_store.query(
            query_vector=query_vector,
            top_k=k,
            filters=filters if filters else None,
        )

        # Fallback: if filters were applied and produced zero results, retry query without filters
        if not results and filters:
            results = self.vector_store.query(
                query_vector=query_vector,
                top_k=k,
                filters=None,
            )

        if not results:
            return []

        formatted_results: list[dict[str, Any]] = []
        for item in results:
            formatted_results.append(
                {
                    "text": item.get("text", ""),
                    "metadata": item.get("metadata", {}),
                    "score": item.get("score"),
                    "chunk_id": item.get("chunk_id", ""),
                    "distance": item.get("distance"),
                }
            )

        return formatted_results

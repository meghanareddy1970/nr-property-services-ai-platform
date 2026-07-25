"""Vector Store package and factory initializer for pluggable vector database backends."""

from app.rag.config import RAGConfig
from app.rag.vector_store.base import BaseVectorStore
from app.rag.vector_store.chroma_store import ChromaVectorStore
from app.rag.vector_store.vertex_store import VertexVectorStore


def get_vector_store(
    provider: str | None = None,
    config: RAGConfig | None = None,
) -> BaseVectorStore:
    """Factory function to dynamically instantiate the active vector store implementation (ChromaDB or Vertex AI)."""
    cfg = config or RAGConfig()
    selected_provider = (provider or cfg.vector_store_provider).lower()

    if selected_provider == "chroma":
        return ChromaVectorStore(config=cfg)
    elif selected_provider == "vertex":
        return VertexVectorStore(config=cfg)
    else:
        raise ValueError(f"Unsupported vector store provider '{selected_provider}'.")


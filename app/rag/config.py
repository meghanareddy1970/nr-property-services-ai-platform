"""Configuration parameters and settings for the RAG subsystem."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RAGConfig:
    """Hyperparameters and configuration settings for document ingestion, chunking, vector storage, and retrieval."""

    knowledge_base_dir: str = "knowledge_base"
    embedding_model_name: str = "text-embedding-004"
    embedding_dimension: int = 768
    chunk_size: int = 500
    chunk_overlap: int = 100
    top_k: int = 3
    vector_store_provider: str = "chroma"  # "chroma" or "vertex"
    chroma_db_dir: str = ".chroma_db"
    collection_name: str = "onecore_knowledge_base"

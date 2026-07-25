"""CLI entrypoint script to ingest, chunk, embed, and index knowledge base documents into the active vector store."""

import sys
from pathlib import Path
from typing import Any

from app.rag.config import RAGConfig
from app.rag.document_loader import DocumentLoader
from app.rag.embeddings import EmbeddingService
from app.rag.vector_store import get_vector_store
from app.rag.vector_store.base import BaseVectorStore


def run_ingestion(
    config: RAGConfig | None = None,
    loader: DocumentLoader | None = None,
    embedding_service: EmbeddingService | None = None,
    vector_store: BaseVectorStore | None = None,
    clear_existing: bool = True,
) -> dict[str, int]:
    """Loads documents from knowledge_base/, computes text embeddings, and updates vector store index.

    Args:
        config: Optional RAGConfig configuration instance.
        loader: Optional injected DocumentLoader instance.
        embedding_service: Optional injected EmbeddingService instance.
        vector_store: Optional injected BaseVectorStore instance.
        clear_existing: If True, clears existing vector records to ensure idempotent execution.

    Returns:
        Summary statistics dictionary.
    """
    cfg = config or RAGConfig()
    doc_loader = loader or DocumentLoader(
        chunk_size=cfg.chunk_size,
        chunk_overlap=cfg.chunk_overlap,
    )

    kb_dir = Path(cfg.knowledge_base_dir)
    if not kb_dir.exists():
        print(f"Error: Knowledge base directory '{kb_dir}' does not exist.")
        return {
            "documents_loaded": 0,
            "chunks_created": 0,
            "embeddings_generated": 0,
            "vectors_indexed": 0,
        }

    raw_md_files = list(kb_dir.rglob("*.md"))
    documents_loaded_count = len(raw_md_files)

    chunks = doc_loader.load_documents(kb_dir)
    chunks_created_count = len(chunks)

    if not chunks:
        print(f"No document chunks found in '{kb_dir}'. Ingestion complete.")
        return {
            "documents_loaded": documents_loaded_count,
            "chunks_created": 0,
            "embeddings_generated": 0,
            "vectors_indexed": 0,
        }

    embedder = embedding_service or EmbeddingService(config=cfg)
    store = vector_store or get_vector_store(config=cfg)

    if clear_existing:
        chunk_ids_to_clear = [
            chunk.metadata["chunk_id"]
            for chunk in chunks
            if "chunk_id" in chunk.metadata
        ]
        if chunk_ids_to_clear:
            try:
                store.delete(ids=chunk_ids_to_clear)
            except Exception:
                pass

    embeddings = embedder.embed_chunks(chunks)
    embeddings_generated_count = len(embeddings)

    doc_dicts = [chunk.to_dict() for chunk in chunks]
    store.add_documents(documents=doc_dicts, embeddings=embeddings)
    vectors_indexed_count = len(embeddings)

    summary = {
        "documents_loaded": documents_loaded_count,
        "chunks_created": chunks_created_count,
        "embeddings_generated": embeddings_generated_count,
        "vectors_indexed": vectors_indexed_count,
    }

    print("==================================================")
    print("        Knowledge Base Ingestion Summary          ")
    print("==================================================")
    print(f"Documents Loaded:     {summary['documents_loaded']}")
    print(f"Chunks Created:       {summary['chunks_created']}")
    print(f"Embeddings Generated: {summary['embeddings_generated']}")
    print(f"Vectors Indexed:      {summary['vectors_indexed']}")
    print("==================================================")

    return summary


if __name__ == "__main__":
    run_ingestion()

"""Unit tests for knowledge base ingestion pipeline script (scripts/ingest_kb.py)."""

import pytest
from pathlib import Path
from unittest.mock import MagicMock
from app.rag.config import RAGConfig
from app.rag.document_loader import DocumentChunk
from app.rag.vector_store.base import BaseVectorStore
from scripts.ingest_kb import run_ingestion


def test_run_ingestion_success(tmp_path: Path) -> None:
    # Setup temporary knowledge_base directory with sample files
    kb_dir = tmp_path / "knowledge_base"
    kb_dir.mkdir()
    doc1 = kb_dir / "policy.md"
    doc1.write_text("# Policy Header\n\nCancellation policy details.", encoding="utf-8")

    custom_config = RAGConfig(knowledge_base_dir=str(kb_dir))

    mock_loader = MagicMock()
    mock_chunk = DocumentChunk(
        text="Cancellation policy details.",
        metadata={"chunk_id": "policy_chunk_001", "source_file": "policy.md"},
    )
    mock_loader.load_documents.return_value = [mock_chunk]

    mock_embedder = MagicMock()
    dummy_vector = [0.1] * 768
    mock_embedder.embed_chunks.return_value = [dummy_vector]

    mock_store = MagicMock(spec=BaseVectorStore)

    summary = run_ingestion(
        config=custom_config,
        loader=mock_loader,
        embedding_service=mock_embedder,
        vector_store=mock_store,
        clear_existing=True,
    )

    assert summary["documents_loaded"] == 1
    assert summary["chunks_created"] == 1
    assert summary["embeddings_generated"] == 1
    assert summary["vectors_indexed"] == 1

    mock_loader.load_documents.assert_called_once_with(kb_dir)
    mock_store.delete.assert_called_once_with(ids=["policy_chunk_001"])
    mock_embedder.embed_chunks.assert_called_once_with([mock_chunk])
    mock_store.add_documents.assert_called_once_with(
        documents=[mock_chunk.to_dict()],
        embeddings=[dummy_vector],
    )


def test_run_ingestion_nonexistent_directory() -> None:
    non_existent_config = RAGConfig(knowledge_base_dir="/non/existent/dir")

    summary = run_ingestion(config=non_existent_config)

    assert summary["documents_loaded"] == 0
    assert summary["chunks_created"] == 0
    assert summary["embeddings_generated"] == 0
    assert summary["vectors_indexed"] == 0


def test_run_ingestion_empty_directory(tmp_path: Path) -> None:
    empty_kb_dir = tmp_path / "empty_kb"
    empty_kb_dir.mkdir()
    config = RAGConfig(knowledge_base_dir=str(empty_kb_dir))

    mock_loader = MagicMock()
    mock_loader.load_documents.return_value = []

    summary = run_ingestion(config=config, loader=mock_loader)

    assert summary["documents_loaded"] == 0
    assert summary["chunks_created"] == 0
    assert summary["embeddings_generated"] == 0
    assert summary["vectors_indexed"] == 0

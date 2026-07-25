"""Unit tests for KnowledgeRetriever using mock EmbeddingService and BaseVectorStore."""

import pytest
from unittest.mock import MagicMock
from app.rag.config import RAGConfig
from app.rag.retriever import KnowledgeRetriever
from app.rag.vector_store.base import BaseVectorStore


def test_retrieve_success() -> None:
    mock_store = MagicMock(spec=BaseVectorStore)
    mock_embedding_service = MagicMock()

    dummy_vector = [0.1] * 768
    mock_embedding_service.embed_text.return_value = dummy_vector
    mock_store.query.return_value = [
        {
            "chunk_id": "cancellation_001",
            "text": "Cancellation 24h policy.",
            "metadata": {"category": "cancellation", "source_file": "policy.md"},
            "distance": 0.1,
            "score": 0.9,
        }
    ]

    retriever = KnowledgeRetriever(
        vector_store=mock_store,
        embedding_service=mock_embedding_service,
    )

    results = retriever.retrieve("cancellation fee?")

    assert len(results) == 1
    assert results[0]["chunk_id"] == "cancellation_001"
    assert results[0]["text"] == "Cancellation 24h policy."
    assert results[0]["score"] == 0.9
    assert results[0]["metadata"]["category"] == "cancellation"

    mock_embedding_service.embed_text.assert_called_once_with("cancellation fee?")
    mock_store.query.assert_called_once_with(
        query_vector=dummy_vector,
        top_k=3,
        filters=None,
    )


def test_retrieve_empty_query() -> None:
    mock_store = MagicMock(spec=BaseVectorStore)
    mock_embedding_service = MagicMock()

    retriever = KnowledgeRetriever(
        vector_store=mock_store,
        embedding_service=mock_embedding_service,
    )

    assert retriever.retrieve("") == []
    assert retriever.retrieve("   ") == []
    mock_embedding_service.embed_text.assert_not_called()
    mock_store.query.assert_not_called()


def test_retrieve_with_filters_and_custom_top_k() -> None:
    mock_store = MagicMock(spec=BaseVectorStore)
    mock_embedding_service = MagicMock()

    dummy_vector = [0.2] * 768
    mock_embedding_service.embed_text.return_value = dummy_vector
    mock_store.query.return_value = []

    retriever = KnowledgeRetriever(
        vector_store=mock_store,
        embedding_service=mock_embedding_service,
    )

    results = retriever.retrieve(
        query="packing advice",
        category="moving",
        service_type="Moving",
        source_file="packing.md",
        top_k=5,
        extra_filters={"author": "admin"},
    )

    assert results == []
    # Expect 2 query calls: 1st with filters, 2nd fallback without filters
    assert mock_store.query.call_count == 2
    mock_store.query.assert_any_call(
        query_vector=dummy_vector,
        top_k=5,
        filters={
            "category": "moving",
            "service_type": "Moving",
            "source_file": "packing.md",
            "author": "admin",
        },
    )
    mock_store.query.assert_any_call(
        query_vector=dummy_vector,
        top_k=5,
        filters=None,
    )


def test_retrieve_fallback_when_filtered_query_returns_empty() -> None:
    mock_store = MagicMock(spec=BaseVectorStore)
    mock_embedding_service = MagicMock()

    dummy_vector = [0.3] * 768
    mock_embedding_service.embed_text.return_value = dummy_vector

    fallback_records = [
        {
            "chunk_id": "fallback_chunk_001",
            "text": "General cancellation info.",
            "metadata": {"category": "general"},
            "distance": 0.2,
            "score": 0.8,
        }
    ]
    mock_store.query.side_effect = [[], fallback_records]

    retriever = KnowledgeRetriever(
        vector_store=mock_store,
        embedding_service=mock_embedding_service,
    )

    results = retriever.retrieve(
        query="cancellation notice",
        category="cancellation",
    )

    assert len(results) == 1
    assert results[0]["chunk_id"] == "fallback_chunk_001"
    assert results[0]["text"] == "General cancellation info."

    assert mock_store.query.call_count == 2
    mock_store.query.assert_any_call(
        query_vector=dummy_vector,
        top_k=3,
        filters={"category": "cancellation"},
    )
    mock_store.query.assert_any_call(
        query_vector=dummy_vector,
        top_k=3,
        filters=None,
    )


def test_retrieve_empty_embedding_returns_empty_list() -> None:
    mock_store = MagicMock(spec=BaseVectorStore)
    mock_embedding_service = MagicMock()
    mock_embedding_service.embed_text.return_value = []

    retriever = KnowledgeRetriever(
        vector_store=mock_store,
        embedding_service=mock_embedding_service,
    )

    assert retriever.retrieve("search query") == []
    mock_store.query.assert_not_called()

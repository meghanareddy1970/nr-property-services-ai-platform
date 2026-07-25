"""Unit tests for ChromaVectorStore using mock ChromaDB clients."""

import pytest
from unittest.mock import MagicMock
from app.rag.config import RAGConfig
from app.rag.vector_store.chroma_store import ChromaVectorStore


def create_mock_chroma_client() -> tuple[MagicMock, MagicMock]:
    """Helper to create mock ChromaDB client and collection."""
    mock_collection = MagicMock()
    mock_client = MagicMock()
    mock_client.get_or_create_collection.return_value = mock_collection
    return mock_client, mock_collection


def test_chroma_vector_store_init() -> None:
    mock_client, mock_collection = create_mock_chroma_client()
    config = RAGConfig(collection_name="custom_collection")

    store = ChromaVectorStore(config=config, client=mock_client)

    assert store.client == mock_client
    assert store.collection == mock_collection
    mock_client.get_or_create_collection.assert_called_once_with(
        name="custom_collection",
        metadata={"hnsw:space": "cosine"},
    )


def test_add_documents_success() -> None:
    mock_client, mock_collection = create_mock_chroma_client()
    store = ChromaVectorStore(client=mock_client)

    docs = [
        {
            "text": "Cancellation notice period is 24h.",
            "metadata": {
                "chunk_id": "cancellation_001",
                "source_file": "policy.md",
                "category": "cancellation",
            },
        },
        {
            "text": "Moving service includes 2 helpers.",
            "metadata": {
                "chunk_id": "moving_001",
                "source_file": "moving.md",
                "category": "moving",
            },
        },
    ]
    embeddings = [
        [0.1] * 768,
        [0.2] * 768,
    ]

    store.add_documents(docs, embeddings)

    mock_collection.add.assert_called_once_with(
        ids=["cancellation_001", "moving_001"],
        documents=[
            "Cancellation notice period is 24h.",
            "Moving service includes 2 helpers.",
        ],
        embeddings=embeddings,
        metadatas=[
            {
                "chunk_id": "cancellation_001",
                "source_file": "policy.md",
                "category": "cancellation",
            },
            {
                "chunk_id": "moving_001",
                "source_file": "moving.md",
                "category": "moving",
            },
        ],
    )


def test_add_documents_length_mismatch() -> None:
    mock_client, _ = create_mock_chroma_client()
    store = ChromaVectorStore(client=mock_client)

    docs = [{"text": "Sample"}]
    embeddings = [[0.1] * 768, [0.2] * 768]

    with pytest.raises(ValueError) as exc_info:
        store.add_documents(docs, embeddings)

    assert "Mismatch between number of documents" in str(exc_info.value)


def test_query_success() -> None:
    mock_client, mock_collection = create_mock_chroma_client()
    mock_collection.query.return_value = {
        "ids": [["cancellation_001", "moving_001"]],
        "documents": [["Cancellation info...", "Moving info..."]],
        "metadatas": [[{"category": "cancellation"}, {"category": "moving"}]],
        "distances": [[0.1, 0.3]],
    }

    store = ChromaVectorStore(client=mock_client)
    query_vector = [0.1] * 768
    results = store.query(query_vector=query_vector, top_k=2, filters={"category": "cancellation"})

    assert len(results) == 2
    assert results[0]["chunk_id"] == "cancellation_001"
    assert results[0]["text"] == "Cancellation info..."
    assert results[0]["distance"] == 0.1
    assert abs(results[0]["score"] - 0.9) < 1e-5

    assert results[1]["chunk_id"] == "moving_001"
    assert results[1]["distance"] == 0.3
    assert abs(results[1]["score"] - 0.7) < 1e-5

    mock_collection.query.assert_called_once_with(
        query_embeddings=[query_vector],
        n_results=2,
        where={"category": "cancellation"},
        include=["documents", "metadatas", "distances"],
    )


def test_query_empty_results() -> None:
    mock_client, mock_collection = create_mock_chroma_client()
    mock_collection.query.return_value = {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

    store = ChromaVectorStore(client=mock_client)
    results = store.query([0.1] * 768)

    assert results == []


def test_delete_by_ids() -> None:
    mock_client, mock_collection = create_mock_chroma_client()
    store = ChromaVectorStore(client=mock_client)

    store.delete(ids=["chunk_1", "chunk_2"])
    mock_collection.delete.assert_called_once_with(ids=["chunk_1", "chunk_2"])


def test_delete_by_where() -> None:
    mock_client, mock_collection = create_mock_chroma_client()
    store = ChromaVectorStore(client=mock_client)

    store.delete(where={"category": "moving"})
    mock_collection.delete.assert_called_once_with(where={"category": "moving"})

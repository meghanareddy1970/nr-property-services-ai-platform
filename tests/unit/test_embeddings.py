"""Unit tests for the RAG EmbeddingService using mocks to prevent real Vertex AI API calls."""

import pytest
from unittest.mock import MagicMock
from app.rag.config import RAGConfig
from app.rag.document_loader import DocumentChunk
from app.rag.embeddings import EmbeddingService


def create_mock_embedding_response(values_list: list[list[float]]) -> MagicMock:
    """Helper to create a mock response matching google.genai response structure."""
    mock_embeddings = []
    for vals in values_list:
        emb_obj = MagicMock()
        emb_obj.values = vals
        mock_embeddings.append(emb_obj)

    mock_response = MagicMock()
    mock_response.embeddings = mock_embeddings
    return mock_response


def test_embed_text_success() -> None:
    mock_client = MagicMock()
    expected_vector = [0.1] * 768
    mock_client.models.embed_content.return_value = create_mock_embedding_response([expected_vector])

    service = EmbeddingService(client=mock_client)
    res = service.embed_text("Test question?")

    assert res == expected_vector
    mock_client.models.embed_content.assert_called_once_with(
        model="text-embedding-004",
        contents=["Test question?"],
    )


def test_embed_text_empty_input() -> None:
    mock_client = MagicMock()
    service = EmbeddingService(client=mock_client)
    
    assert service.embed_text("") == []
    assert service.embed_text("   ") == []
    mock_client.models.embed_content.assert_not_called()


def test_embed_batch_chunking() -> None:
    mock_client = MagicMock()
    # 5 texts, batch_size = 2 -> 3 batch calls
    mock_client.models.embed_content.side_effect = [
        create_mock_embedding_response([[0.1] * 768, [0.2] * 768]),
        create_mock_embedding_response([[0.3] * 768, [0.4] * 768]),
        create_mock_embedding_response([[0.5] * 768]),
    ]

    service = EmbeddingService(client=mock_client)
    texts = ["t1", "t2", "t3", "t4", "t5"]
    res = service.embed_batch(texts, batch_size=2)

    assert len(res) == 5
    assert res[0][0] == 0.1
    assert res[2][0] == 0.3
    assert res[4][0] == 0.5
    assert mock_client.models.embed_content.call_count == 3


def test_embed_chunks() -> None:
    mock_client = MagicMock()
    mock_client.models.embed_content.return_value = create_mock_embedding_response([
        [0.1] * 768,
        [0.2] * 768,
    ])

    service = EmbeddingService(client=mock_client)
    chunks = [
        DocumentChunk(text="Chunk 1 text"),
        DocumentChunk(text="Chunk 2 text"),
    ]

    res = service.embed_chunks(chunks)
    assert len(res) == 2
    assert res[0][0] == 0.1
    assert res[1][0] == 0.2
    mock_client.models.embed_content.assert_called_once_with(
        model="text-embedding-004",
        contents=["Chunk 1 text", "Chunk 2 text"],
    )


def test_retry_on_transient_failure() -> None:
    mock_client = MagicMock()
    success_response = create_mock_embedding_response([[0.1] * 768])
    # Fails once with Exception, succeeds on 2nd attempt
    mock_client.models.embed_content.side_effect = [
        Exception("API Rate Limit"),
        success_response,
    ]

    service = EmbeddingService(
        client=mock_client, max_retries=3, initial_retry_delay=0.01
    )
    res = service.embed_text("Retry test")

    assert res == [0.1] * 768
    assert mock_client.models.embed_content.call_count == 2


def test_retry_exceeded_raises_runtime_error() -> None:
    mock_client = MagicMock()
    mock_client.models.embed_content.side_effect = Exception("Persistent API Error")

    service = EmbeddingService(
        client=mock_client, max_retries=2, initial_retry_delay=0.01
    )

    with pytest.raises(RuntimeError) as exc_info:
        service.embed_text("Fail test")

    assert "Embedding API call failed after 2 attempts" in str(exc_info.value)
    assert mock_client.models.embed_content.call_count == 2


def test_custom_config_model_name() -> None:
    custom_config = RAGConfig(embedding_model_name="custom-embedding-model")
    mock_client = MagicMock()
    mock_client.models.embed_content.return_value = create_mock_embedding_response([[0.9] * 768])

    service = EmbeddingService(config=custom_config, client=mock_client)
    service.embed_text("Custom model test")

    mock_client.models.embed_content.assert_called_once_with(
        model="custom-embedding-model",
        contents=["Custom model test"],
    )

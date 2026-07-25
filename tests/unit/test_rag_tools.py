"""Unit tests for search_knowledge_base RAG ADK tool using mocks."""

import pytest
from unittest.mock import MagicMock
from app.rag.tools import search_knowledge_base, set_retriever


def test_search_knowledge_base_success() -> None:
    mock_retriever = MagicMock()
    mock_retriever.retrieve.return_value = [
        {
            "chunk_id": "chunk_001",
            "text": "Cancellation 24 hours in advance incurs 20% fee.",
            "metadata": {
                "source_file": "cancellation_refund_policy.md",
                "section_title": "Cancellation Notice",
                "category": "cancellation",
            },
            "score": 0.95,
            "distance": 0.05,
        }
    ]

    set_retriever(mock_retriever)
    try:
        res = search_knowledge_base(
            query="cancellation notice fee?",
            category="cancellation",
        )

        assert res["status"] == "success"
        assert "Retrieved 1 relevant policy passage(s)" in res["message"]
        assert len(res["results"]) == 1
        assert "### Passage 1 [Source: cancellation_refund_policy.md | Section: Cancellation Notice | Score: 0.95]" in res["formatted_context"]
        assert "Cancellation 24 hours in advance" in res["formatted_context"]

        mock_retriever.retrieve.assert_called_once_with(
            query="cancellation notice fee?",
            category="cancellation",
            service_type=None,
            top_k=None,
        )
    finally:
        set_retriever(None)


def test_search_knowledge_base_empty_query() -> None:
    res = search_knowledge_base(query="  ")
    assert res["status"] == "error"
    assert "Search query cannot be empty" in res["message"]
    assert res["results"] == []
    assert res["formatted_context"] == ""


def test_search_knowledge_base_not_found() -> None:
    mock_retriever = MagicMock()
    mock_retriever.retrieve.return_value = []

    set_retriever(mock_retriever)
    try:
        res = search_knowledge_base(query="unknown policy query")

        assert res["status"] == "not_found"
        assert "No relevant company policies or guidelines found" in res["message"]
        assert res["results"] == []
        assert res["formatted_context"] == ""
    finally:
        set_retriever(None)


def test_search_knowledge_base_exception_handling() -> None:
    mock_retriever = MagicMock()
    mock_retriever.retrieve.side_effect = Exception("Vector DB connection error")

    set_retriever(mock_retriever)
    try:
        res = search_knowledge_base(query="error query")

        assert res["status"] == "error"
        assert "Failed to perform knowledge base search: Vector DB connection error" in res["message"]
        assert res["results"] == []
    finally:
        set_retriever(None)

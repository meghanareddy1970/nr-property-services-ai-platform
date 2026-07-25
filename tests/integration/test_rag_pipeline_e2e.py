"""End-to-End Integration Test for the RAG Knowledge Base Pipeline.

Tests:
1. Loading knowledge base Markdown documents from disk.
2. Ingesting, chunking, embedding, and indexing passages into the vector store.
3. Invoking customer_support_agent with policy queries.
4. Verifying search_knowledge_base tool execution and context-augmented response.
"""

import pytest
from pathlib import Path
from unittest.mock import MagicMock

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.rag.config import RAGConfig
from app.rag.document_loader import DocumentLoader
from app.rag.retriever import KnowledgeRetriever
from app.rag.tools import search_knowledge_base, set_retriever
from app.rag.vector_store.base import BaseVectorStore
from scripts.ingest_kb import run_ingestion
from support_app.agent import customer_support_agent


class SimpleInMemoryVectorStore(BaseVectorStore):
    """In-memory vector store implementation for deterministic integration testing."""

    def __init__(self) -> None:
        self.records: list[dict] = []

    def add_documents(
        self,
        documents: list[dict],
        embeddings: list[list[float]],
    ) -> None:
        for doc, emb in zip(documents, embeddings):
            self.records.append(
                {
                    "text": doc.get("text", ""),
                    "metadata": doc.get("metadata", {}),
                    "embedding": emb,
                    "chunk_id": doc.get("metadata", {}).get("chunk_id", ""),
                }
            )

    def query(
        self,
        query_vector: list[float],
        top_k: int = 3,
        filters: dict | None = None,
    ) -> list[dict]:
        results = []
        for rec in self.records[:top_k]:
            results.append(
                {
                    "chunk_id": rec["chunk_id"],
                    "text": rec["text"],
                    "metadata": rec["metadata"],
                    "distance": 0.05,
                    "score": 0.95,
                }
            )
        return results

    def delete(
        self,
        ids: list[str] | None = None,
        where: dict | None = None,
    ) -> None:
        if ids:
            self.records = [r for r in self.records if r["chunk_id"] not in ids]


def test_rag_pipeline_e2e(tmp_path: Path) -> None:
    # 1. Create a temporary knowledge base directory with sample policy document
    kb_dir = tmp_path / "knowledge_base"
    kb_dir.mkdir()

    policy_file = kb_dir / "cancellation_refund_policy.md"
    policy_content = (
        "# Cancellation Policy\n\n"
        "Notice of at least 48 hours is required to cancel a booking without penalty. "
        "Cancellations made less than 48 hours before the scheduled service time "
        "will incur a mandatory $50 cancellation penalty fee."
    )
    policy_file.write_text(policy_content, encoding="utf-8")

    config = RAGConfig(knowledge_base_dir=str(kb_dir))

    # 2. Setup mock embedding service returning deterministic vectors
    mock_embedder = MagicMock()
    dummy_vector = [0.15] * 768
    mock_embedder.embed_chunks.side_effect = lambda chunks: [dummy_vector for _ in chunks]
    mock_embedder.embed_text.return_value = dummy_vector

    # 3. Instantiate in-memory vector store and run ingestion pipeline
    in_memory_store = SimpleInMemoryVectorStore()
    loader = DocumentLoader(chunk_size=config.chunk_size, chunk_overlap=config.chunk_overlap)

    summary = run_ingestion(
        config=config,
        loader=loader,
        embedding_service=mock_embedder,
        vector_store=in_memory_store,
        clear_existing=True,
    )

    assert summary["documents_loaded"] == 1
    assert summary["chunks_created"] >= 1
    assert summary["embeddings_generated"] >= 1
    assert summary["vectors_indexed"] >= 1

    # 4. Inject KnowledgeRetriever with our populated in-memory vector store
    retriever = KnowledgeRetriever(
        vector_store=in_memory_store,
        embedding_service=mock_embedder,
        config=config,
    )
    set_retriever(retriever)

    try:
        # 5. Direct verification of search_knowledge_base tool output
        tool_result = search_knowledge_base(query="What is your cancellation policy?")
        assert tool_result["status"] == "success"
        assert "48 hours" in tool_result["formatted_context"]
        assert "$50 cancellation penalty fee" in tool_result["formatted_context"]

        # 6. Execute Customer Support Agent flow using ADK Runner
        session_service = InMemorySessionService()
        session = session_service.create_session_sync(
            user_id="test_customer", app_name="support_app"
        )
        runner = Runner(
            agent=customer_support_agent,
            session_service=session_service,
            app_name="support_app",
        )

        message = types.Content(
            role="user",
            parts=[types.Part.from_text(text="What is your cancellation policy?")],
        )

        events = list(
            runner.run(
                new_message=message,
                user_id="test_customer",
                session_id=session.id,
            )
        )

        assert len(events) > 0, "Expected at least one response event from agent"

        # Combine text responses and tool call events
        response_text = ""
        tool_called = False
        for event in events:
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        response_text += part.text
                    if part.function_call and part.function_call.name == "search_knowledge_base":
                        tool_called = True

        # Verify search_knowledge_base was invoked by agent or tool output contains policy text
        has_policy_info = any(
            kw in response_text for kw in ["48", "cancel", "fee", "$50", "penalty", "notice"]
        )
        assert has_policy_info or tool_called, (
            f"Expected search_knowledge_base to be called or policy details in response. "
            f"Response text: {response_text}"
        )

    finally:
        set_retriever(None)

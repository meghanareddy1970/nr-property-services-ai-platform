"""Google ADK Function Tool wrapper exposing knowledge base search to AI Agents."""

from typing import Any
from app.rag.config import RAGConfig
from app.rag.retriever import KnowledgeRetriever
from app.rag.vector_store import get_vector_store


_custom_retriever: KnowledgeRetriever | None = None


def set_retriever(retriever: KnowledgeRetriever | None) -> None:
    """Helper function to inject a custom KnowledgeRetriever instance (e.g. for testing)."""
    global _custom_retriever
    _custom_retriever = retriever


def search_knowledge_base(
    query: str,
    category: str | None = None,
    service_type: str | None = None,
    top_k: int | None = None,
) -> dict[str, Any]:
    """ADK Function Tool exposed to Gemini Agents to retrieve official company policies, FAQs, and service rules.

    Args:
        query: The customer question or search query string.
        category: Optional category metadata filter (e.g. 'cancellation', 'insurance', 'faqs').
        service_type: Optional service type filter (e.g. 'Moving', 'Cleaning').
        top_k: Optional maximum number of passage results to return.

    Returns:
        A dictionary containing status, structured results, formatted LLM context snippet, and summary message.
    """
    cleaned_query = query.strip() if query else ""
    if not cleaned_query:
        return {
            "status": "error",
            "message": "Search query cannot be empty.",
            "results": [],
            "formatted_context": "",
        }

    try:
        retriever = _custom_retriever
        if retriever is None:
            config = RAGConfig()
            vector_store = get_vector_store(config=config)
            retriever = KnowledgeRetriever(vector_store=vector_store, config=config)

        results = retriever.retrieve(
            query=cleaned_query,
            category=category,
            service_type=service_type,
            top_k=top_k,
        )

        if not results:
            return {
                "status": "not_found",
                "message": "No relevant company policies or guidelines found for your query.",
                "results": [],
                "formatted_context": "",
            }

        context_passages: list[str] = []
        for idx, item in enumerate(results, 1):
            text = item.get("text", "")
            meta = item.get("metadata", {})
            source = meta.get("source_file", "Unknown Source")
            section = meta.get("section_title", "General")
            score = item.get("score")
            score_str = f"{score:.2f}" if isinstance(score, (int, float)) else "N/A"

            passage = (
                f"### Passage {idx} [Source: {source} | Section: {section} | Score: {score_str}]\n"
                f"{text}"
            )
            context_passages.append(passage)

        formatted_context = "\n\n".join(context_passages)

        return {
            "status": "success",
            "message": f"Retrieved {len(results)} relevant policy passage(s).",
            "results": results,
            "formatted_context": formatted_context,
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to perform knowledge base search: {e!s}",
            "results": [],
            "formatted_context": "",
        }

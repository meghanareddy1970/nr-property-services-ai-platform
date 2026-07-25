"""Embedding service module for generating vector representations using Google Vertex AI text-embedding-004."""

import time
from typing import Any, Callable
from google.genai import Client

from app.rag.config import RAGConfig
from app.rag.document_loader import DocumentChunk


class EmbeddingService:
    """Production-ready embedding service wrapping Vertex AI text-embedding-004 with batching and retry logic."""

    def __init__(
        self,
        config: RAGConfig | None = None,
        client: Client | None = None,
        max_retries: int = 3,
        initial_retry_delay: float = 1.0,
    ) -> None:
        self.config = config or RAGConfig()
        self._client = client
        self.max_retries = max_retries
        self.initial_retry_delay = initial_retry_delay

    def _get_client(self) -> Client:
        """Lazily initializes the Google GenAI Client if not injected."""
        if self._client is None:
            self._client = Client()
        return self._client

    def _call_with_retry(self, func: Callable[[], Any]) -> Any:
        """Executes API function with exponential backoff retries on failure."""
        delay = self.initial_retry_delay
        last_exception = None

        for attempt in range(self.max_retries):
            try:
                return func()
            except Exception as e:
                last_exception = e
                if attempt == self.max_retries - 1:
                    raise RuntimeError(
                        f"Embedding API call failed after {self.max_retries} attempts: {e!s}"
                    ) from e
                time.sleep(delay)
                delay *= 2.0

        if last_exception:
            raise last_exception

    def _embed_batch_direct(self, texts: list[str]) -> list[list[float]]:
        """Invokes GenAI client model embed_content directly for a batch of strings."""
        client = self._get_client()

        def _api_call() -> list[list[float]]:
            response = client.models.embed_content(
                model=self.config.embedding_model_name,
                contents=texts,
            )
            if not hasattr(response, "embeddings") or not response.embeddings:
                return []
            return [emb.values for emb in response.embeddings]

        return self._call_with_retry(_api_call)

    def embed_text(self, text: str) -> list[float]:
        """Generates a dense vector embedding for a single text string."""
        cleaned = text.strip() if text else ""
        if not cleaned:
            return []

        res = self.embed_batch([cleaned], batch_size=1)
        return res[0] if res else []

    def embed_batch(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """Generates embeddings for a list of texts in batches of batch_size."""
        if not texts:
            return []

        all_embeddings: list[list[float]] = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            batch_embeddings = self._embed_batch_direct(batch)
            all_embeddings.extend(batch_embeddings)

        return all_embeddings

    def embed_chunks(
        self, chunks: list[DocumentChunk], batch_size: int = 32
    ) -> list[list[float]]:
        """Extracts text content from DocumentChunk instances and generates vector embeddings."""
        if not chunks:
            return []
        texts = [chunk.text for chunk in chunks]
        return self.embed_batch(texts, batch_size=batch_size)

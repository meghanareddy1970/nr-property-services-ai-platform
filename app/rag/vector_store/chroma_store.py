"""ChromaDB implementation of BaseVectorStore for local persistent vector storage."""

from typing import Any

try:
    import chromadb
except ImportError:
    chromadb = None

from app.rag.config import RAGConfig
from app.rag.vector_store.base import BaseVectorStore


class ChromaVectorStore(BaseVectorStore):
    """Local disk-persistent vector storage implementation using ChromaDB."""

    def __init__(
        self,
        config: RAGConfig | None = None,
        client: Any | None = None,
    ) -> None:
        self.config = config or RAGConfig()
        if client is not None:
            self.client = client
        else:
            if chromadb is None:
                raise ImportError(
                    "chromadb package is not installed. Please install chromadb to use ChromaVectorStore."
                )
            self.client = chromadb.PersistentClient(path=self.config.chroma_db_dir)

        if hasattr(self.client, "get_or_create_collection"):
            self.collection = self.client.get_or_create_collection(
                name=self.config.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        else:
            self.collection = getattr(self.client, "collection", None)

    def add_documents(
        self,
        documents: list[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> None:
        """Indexes text passages, embeddings, and metadata into ChromaDB collection."""
        if not documents or not embeddings:
            return

        if len(documents) != len(embeddings):
            raise ValueError(
                f"Mismatch between number of documents ({len(documents)}) and embeddings ({len(embeddings)})."
            )

        ids: list[str] = []
        texts: list[str] = []
        metadatas: list[dict[str, Any]] = []

        for idx, doc in enumerate(documents):
            text_content = doc.get("text", "")
            meta = doc.get("metadata", {}).copy()

            chunk_id = meta.get("chunk_id", f"chunk_{idx:04d}")
            ids.append(str(chunk_id))
            texts.append(text_content)

            cleaned_meta = {
                k: v
                for k, v in meta.items()
                if isinstance(v, (str, int, float, bool))
            }
            metadatas.append(cleaned_meta)

        if self.collection is not None:
            self.collection.add(
                ids=ids,
                documents=texts,
                embeddings=embeddings,
                metadatas=metadatas,
            )

    def query(
        self,
        query_vector: list[float],
        top_k: int = 3,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Queries local ChromaDB index and returns matching passages with metadata and similarity scores."""
        if not query_vector or self.collection is None:
            return []

        k = top_k or self.config.top_k
        where_filter = filters if filters else None

        results = self.collection.query(
            query_embeddings=[query_vector],
            n_results=k,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        if not results or not results.get("ids") or not results["ids"][0]:
            return []

        ids_list = results["ids"][0]
        docs_list = results.get("documents", [[]])[0]
        meta_list = results.get("metadatas", [[]])[0]
        dist_list = results.get("distances", [[]])[0]

        formatted_results: list[dict[str, Any]] = []

        for i in range(len(ids_list)):
            chunk_id = ids_list[i]
            text = docs_list[i] if i < len(docs_list) else ""
            metadata = meta_list[i] if i < len(meta_list) else {}
            distance = dist_list[i] if i < len(dist_list) else None

            similarity_score = (1.0 - float(distance)) if distance is not None else None

            formatted_results.append(
                {
                    "chunk_id": chunk_id,
                    "text": text,
                    "metadata": metadata,
                    "distance": distance,
                    "score": similarity_score,
                }
            )

        return formatted_results

    def delete(
        self,
        ids: list[str] | None = None,
        where: dict[str, Any] | None = None,
    ) -> None:
        """Deletes documents from the ChromaDB collection by IDs or metadata filter."""
        if self.collection is None:
            return

        if ids:
            self.collection.delete(ids=ids)
        elif where:
            self.collection.delete(where=where)

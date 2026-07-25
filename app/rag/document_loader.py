"""Document loader and semantic chunker module for parsing Markdown files from the knowledge base."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class DocumentChunk:
    """Represents a chunked document passage with associated metadata for vector indexing."""

    text: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Converts the chunk object to a dictionary."""
        return {
            "text": self.text,
            "metadata": self.metadata,
        }


class DocumentLoader:
    """Loads Markdown (.md) documents recursively, extracts section headers, and splits text into overlapping chunks."""

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 100) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def load_documents(self, directory_path: str | Path = "knowledge_base") -> list[DocumentChunk]:
        """Loads every Markdown file recursively from directory_path and returns chunk objects."""
        dir_path = Path(directory_path)
        if not dir_path.exists() or not dir_path.is_dir():
            return []

        chunks: list[DocumentChunk] = []
        md_files = sorted(dir_path.rglob("*.md"))

        for file_path in md_files:
            file_chunks = self.process_file(file_path, base_dir=dir_path)
            chunks.extend(file_chunks)

        return chunks

    def process_file(self, file_path: Path, base_dir: Path) -> list[DocumentChunk]:
        """Parses a single Markdown file, extracts headings, and returns chunk objects with metadata."""
        if not file_path.exists():
            return []

        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception:
            return []

        rel_path = file_path.relative_to(base_dir)
        source_file = file_path.name

        parent_parts = rel_path.parent.parts
        category = "/".join(parent_parts) if parent_parts else "general"

        sections = self._extract_sections(content)
        chunks: list[DocumentChunk] = []
        stem = file_path.stem.lower().replace(" ", "_")
        chunk_counter = 1

        for section_title, section_text in sections:
            section_chunks = self.chunk_text(section_text)
            for text in section_chunks:
                chunk_id = f"{stem}_chunk_{chunk_counter:03d}"
                metadata = {
                    "source_file": source_file,
                    "category": category,
                    "section_title": section_title,
                    "chunk_id": chunk_id,
                }
                chunks.append(DocumentChunk(text=text, metadata=metadata))
                chunk_counter += 1

        return chunks

    def chunk_text(self, text: str) -> list[str]:
        """Splits a text string into chunks of chunk_size with chunk_overlap."""
        cleaned_text = text.strip()
        if not cleaned_text:
            return []

        if len(cleaned_text) <= self.chunk_size:
            return [cleaned_text]

        chunks: list[str] = []
        start = 0
        text_len = len(cleaned_text)
        step = max(1, self.chunk_size - self.chunk_overlap)

        while start < text_len:
            end = start + self.chunk_size
            chunk = cleaned_text[start:end].strip()
            if chunk:
                chunks.append(chunk)
            if end >= text_len:
                break
            start += step

        return chunks

    def _extract_sections(self, content: str) -> list[tuple[str, str]]:
        """Parses markdown text into (section_title, section_text) blocks based on markdown headers."""
        sections: list[tuple[str, str]] = []
        current_title = "General"
        current_lines: list[str] = []

        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                text_block = "\n".join(current_lines).strip()
                if text_block:
                    sections.append((current_title, text_block))
                    current_lines = []
                header_text = stripped.lstrip("#").strip()
                if header_text:
                    current_title = header_text
            else:
                current_lines.append(line)

        text_block = "\n".join(current_lines).strip()
        if text_block:
            sections.append((current_title, text_block))

        return sections

"""Unit tests for the RAG DocumentLoader module."""

import pytest
from pathlib import Path
from app.rag.document_loader import DocumentLoader, DocumentChunk


def test_document_chunk_to_dict() -> None:
    chunk = DocumentChunk(
        text="Sample text passage",
        metadata={
            "source_file": "test.md",
            "category": "general",
            "section_title": "Sample Header",
            "chunk_id": "test_chunk_001",
        },
    )
    d = chunk.to_dict()
    assert d["text"] == "Sample text passage"
    assert d["metadata"]["source_file"] == "test.md"
    assert d["metadata"]["category"] == "general"
    assert d["metadata"]["section_title"] == "Sample Header"
    assert d["metadata"]["chunk_id"] == "test_chunk_001"


def test_chunk_text_sliding_window() -> None:
    loader = DocumentLoader(chunk_size=500, chunk_overlap=100)
    
    # Short text
    short_text = "This is a short passage."
    short_chunks = loader.chunk_text(short_text)
    assert len(short_chunks) == 1
    assert short_chunks[0] == short_text

    # Long text (1200 characters)
    long_text = "A" * 1200
    long_chunks = loader.chunk_text(long_text)
    assert len(long_chunks) == 3
    # First chunk: 0 to 500
    assert len(long_chunks[0]) == 500
    # Step = 400, second chunk: 400 to 900
    assert len(long_chunks[1]) == 500
    # Third chunk: 800 to 1200
    assert len(long_chunks[2]) == 400


def test_extract_sections() -> None:
    loader = DocumentLoader()
    markdown = """
# Intro Section

This is the introduction text.

## Cancellation Policy

If you cancel 24 hours prior, fee is 20%.

### Exceptions

Emergency exceptions apply for severe weather.
"""
    sections = loader._extract_sections(markdown)
    assert len(sections) == 3
    assert sections[0][0] == "Intro Section"
    assert "introduction text" in sections[0][1]
    assert sections[1][0] == "Cancellation Policy"
    assert "24 hours prior" in sections[1][1]
    assert sections[2][0] == "Exceptions"
    assert "severe weather" in sections[2][1]


def test_load_documents_recursive(tmp_path: Path) -> None:
    kb_dir = tmp_path / "knowledge_base"
    kb_dir.mkdir()
    
    # File in root
    file1 = kb_dir / "policy.md"
    file1.write_text("# Main Policy\n\nGeneral policy details here.", encoding="utf-8")
    
    # File in subfolder
    sub_dir = kb_dir / "moving"
    sub_dir.mkdir()
    file2 = sub_dir / "packing.md"
    file2.write_text("# Packing Guide\n\nHow to pack fragile items.", encoding="utf-8")
    
    loader = DocumentLoader(chunk_size=500, chunk_overlap=100)
    chunks = loader.load_documents(kb_dir)
    
    assert len(chunks) == 2
    
    # Check root file chunk
    c1 = next(c for c in chunks if c.metadata["source_file"] == "policy.md")
    assert c1.metadata["category"] == "general"
    assert c1.metadata["section_title"] == "Main Policy"
    assert c1.metadata["chunk_id"] == "policy_chunk_001"
    assert "General policy details" in c1.text
    
    # Check nested file chunk
    c2 = next(c for c in chunks if c.metadata["source_file"] == "packing.md")
    assert c2.metadata["category"] == "moving"
    assert c2.metadata["section_title"] == "Packing Guide"
    assert c2.metadata["chunk_id"] == "packing_chunk_001"
    assert "fragile items" in c2.text


def test_nonexistent_directory() -> None:
    loader = DocumentLoader()
    chunks = loader.load_documents("/path/does/not/exist")
    assert chunks == []

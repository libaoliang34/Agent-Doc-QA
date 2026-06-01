from __future__ import annotations

from typing import Any

from llama_index.core.schema import TextNode

from src.ingest.structured_chunker import StructuredChunk


def structured_chunk_to_text_node(chunk: StructuredChunk, document_id: str, version: str) -> TextNode:
    """Convert our StructuredChunk to a LlamaIndex TextNode.

    Keep metadata stable for citations and verification.
    """

    block_type = "TABLE" if str(chunk.chunk_type).lower() == "table" else "TEXT"
    section_path_str = " / ".join(chunk.section_path or [])

    metadata: dict[str, Any] = {
        "document_id": document_id,
        "version": version,
        # Citation-critical fields
        "chunk_id": chunk.chunk_id,
        "title": chunk.title,
        "clause_no": (chunk.metadata or {}).get("clause_no") or "UNKNOWN",
        "page_start": int(chunk.page_start or 0),
        "page_end": int(chunk.page_end or chunk.page_start or 0),
        "section_path": section_path_str,
        # Structured fields (future citation UX)
        "section_path_list": list(chunk.section_path or []),
        "chunk_type": str(chunk.chunk_type),
        "block_type": block_type,
        "bbox": chunk.bbox,
        "source": (chunk.metadata or {}).get("source") or "mineru_v2",
    }

    # Preserve any additional metadata (do not override our canonical keys)
    for k, v in dict(chunk.metadata or {}).items():
        metadata.setdefault(k, v)

    return TextNode(text=chunk.content, metadata=metadata, id_=chunk.chunk_id)

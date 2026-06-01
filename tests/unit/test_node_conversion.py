from __future__ import annotations

from src.ingest.structured_chunker import StructuredChunk
from src.retrieval.node_conversion import structured_chunk_to_text_node


def test_structured_chunk_to_text_node_metadata_is_citation_ready():
    sc = StructuredChunk(
        chunk_id="c1",
        title="3技术要求",
        section_path=["3技术要求"],
        content="3.1 键的抗拉强度应大于等于590MPa。",
        page_start=3,
        page_end=3,
        chunk_type="text",
        bbox=[1, 2, 3, 4],
        metadata={"source": "mineru_v2", "clause_no": "3"},
    )

    n = structured_chunk_to_text_node(sc, document_id="d", version="v1")

    assert n.text == sc.content
    assert n.node_id == "c1"

    md = dict(n.metadata or {})
    assert md["chunk_id"] == "c1"
    assert md["title"] == "3技术要求"
    assert md["clause_no"] == "3"
    assert md["page_start"] == 3
    assert md["page_end"] == 3
    assert md["block_type"] == "TEXT"
    assert md["section_path"]

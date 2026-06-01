from __future__ import annotations

from pathlib import Path


def test_mineru_v2_tree_and_chunking(tmp_path: Path):
    from src.ingest.mineru_v2_document_parser import MinerUDocumentParser
    from src.ingest.structured_chunker import MinerUV2StructuredChunker, StructuredChunkingConfig

    # Minimal v2-like payload: 1 page
    payload = [
        [
            {"type": "title", "content": {"title_content": [{"content": "1Scope"}], "level": 2}, "bbox": [1, 2, 3, 4]},
            {"type": "paragraph", "content": {"paragraph_content": [{"content": "1.1This standard specifies ..."}]}, "bbox": [1, 2, 3, 4]},
            {
                "type": "table",
                "content": {
                    "table_caption": [{"content": "Table1"}],
                    "html": "<table><tr><td>A</td></tr></table>",
                    "table_footnote": [{"content": "Note1"}],
                },
                "bbox": [10, 20, 30, 40],
            },
        ]
    ]

    p = tmp_path / "x_content_list_v2.json"
    p.write_text(__import__("json").dumps(payload, ensure_ascii=False), encoding="utf-8")

    parser = MinerUDocumentParser()
    blocks = parser.load_blocks(p)
    tree = parser.build_tree(document_id="d", blocks=blocks)

    chunker = MinerUV2StructuredChunker(StructuredChunkingConfig(max_section_chars=6000))
    structured, chunks = chunker.chunk(tree)

    # Expect one text chunk for section + one table chunk
    assert any(sc.chunk_type == "text" and sc.title == "1Scope" for sc in structured)
    assert any(sc.chunk_type == "table" and sc.title == "Table1" for sc in structured)

    # Clause should be derived from title
    text_chunks = [c for c in chunks if c.block_type == "TEXT"]
    assert text_chunks[0].clause_no == "1"

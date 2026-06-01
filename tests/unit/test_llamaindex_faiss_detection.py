from __future__ import annotations

from pathlib import Path

from src.retrieval.llamaindex_layer import _looks_like_faiss_index_file


def test_looks_like_faiss_index_file_detects_magic_header(tmp_path: Path):
    p = tmp_path / "default__vector_store.json"
    # FAISS index files start with magic header 'IxFI'
    p.write_bytes(b"IxFI" + b"\x00" * 64)
    assert _looks_like_faiss_index_file(p) is True


def test_looks_like_faiss_index_file_false_for_json(tmp_path: Path):
    p = tmp_path / "default__vector_store.json"
    p.write_text('{"hello": "world"}', encoding="utf-8")
    assert _looks_like_faiss_index_file(p) is False

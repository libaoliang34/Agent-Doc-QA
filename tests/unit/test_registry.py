from __future__ import annotations

from pathlib import Path

from src.infrastructure.registry.sqlite_registry import DocumentRegistryItem, SqliteRegistry


def test_sqlite_registry_upsert_and_get(tmp_path: Path):
    db = tmp_path / "registry.sqlite"
    reg = SqliteRegistry(db)

    item = DocumentRegistryItem(doc_id="d1", version="v1", index_dir="artifacts/index/d1", domain="standard")
    reg.upsert(item)

    got = reg.get("d1")
    assert got is not None
    assert got.doc_id == "d1"
    assert got.domain == "standard"

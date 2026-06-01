from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass
class DocumentRegistryItem:
    doc_id: str
    version: str
    index_dir: str
    domain: str


class SqliteRegistry:
    """A minimal local registry for MVP.

    We persist doc metadata needed for QA runtime (index_dir, domain) to keep
    the system reproducible and migratable across domains.
    """

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    doc_id TEXT PRIMARY KEY,
                    version TEXT NOT NULL,
                    index_dir TEXT NOT NULL,
                    domain TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def upsert(self, item: DocumentRegistryItem) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (doc_id, version, index_dir, domain)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(doc_id) DO UPDATE SET
                    version=excluded.version,
                    index_dir=excluded.index_dir,
                    domain=excluded.domain
                """,
                (item.doc_id, item.version, item.index_dir, item.domain),
            )
            conn.commit()

    def get(self, doc_id: str) -> DocumentRegistryItem | None:
        with self._connect() as conn:
            cur = conn.execute(
                "SELECT doc_id, version, index_dir, domain FROM documents WHERE doc_id = ?",
                (doc_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return DocumentRegistryItem(doc_id=row[0], version=row[1], index_dir=row[2], domain=row[3])

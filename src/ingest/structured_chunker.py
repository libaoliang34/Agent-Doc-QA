from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from src.domain.entities import Chunk
from src.ingest.mineru_v2_document_parser import DocumentNode, DocumentTree, derive_clause_no


logger = logging.getLogger(__name__)


@dataclass
class StructuredChunk:
    chunk_id: str
    title: str
    section_path: list[str]
    content: str
    page_start: int
    page_end: int
    chunk_type: str  # text | table
    bbox: list[int] | None
    metadata: dict[str, Any]


@dataclass
class StructuredChunkingConfig:
    # Soft limit to decide whether to aggregate a whole section subtree.
    # We never split paragraphs; we only split by subsection boundaries.
    max_section_chars: int = 2500


class MinerUV2StructuredChunker:
    def __init__(self, cfg: StructuredChunkingConfig | None = None):
        self.cfg = cfg or StructuredChunkingConfig()

    def chunk(self, tree: DocumentTree) -> tuple[list[StructuredChunk], list[Chunk]]:
        # Tables must always be independent chunks and must not be skipped by early returns.
        table_chunks = self._collect_table_chunks(tree.root, parent_path=[])
        text_chunks = self._emit_text_chunks(tree.root, parent_path=[])

        structured = table_chunks + text_chunks

        # Convert to domain Chunk for indexing (keep metadata for retrieval/citation)
        chunks: list[Chunk] = []
        for sc in structured:
            block_type = "TABLE" if sc.chunk_type == "table" else "TEXT"
            clause_no = sc.metadata.get("clause_no") or "UNKNOWN"
            chunks.append(
                Chunk(
                    chunk_id=sc.chunk_id,
                    page_start=sc.page_start,
                    page_end=sc.page_end,
                    block_type=block_type,  # type: ignore
                    text=sc.content,
                    clause_no=str(clause_no),
                    section_path=" / ".join(sc.section_path),
                    metadata=dict(sc.metadata),
                )
            )

        logger.info(
            "structured_chunking_done sections=%s tables=%s total_chunks=%s",
            sum(1 for c in structured if c.chunk_type == "text"),
            sum(1 for c in structured if c.chunk_type == "table"),
            len(structured),
        )
        return structured, chunks

    def _emit_text_chunks(self, node: DocumentNode, parent_path: list[str]) -> list[StructuredChunk]:
        """Emit TEXT chunks only (tables are collected separately)."""

        path = self._extend_path(parent_path, node)
        out: list[StructuredChunk] = []

        if self._is_indexable_section(node):
            subtree_text, page_start, page_end = self._render_subtree_text(node)
            indexable_children = [c for c in node.children if self._is_indexable_section(c)]

            # If a chapter has explicit subsection titles (from MinerU title blocks),
            # prefer splitting by those subsection boundaries.
            clause = derive_clause_no(node.title)
            force_split_by_subsections = False
            if clause != "UNKNOWN" and clause.isdigit():
                explicit_depth2 = [
                    c
                    for c in indexable_children
                    if getattr(c, "is_explicit_title", False) and self._is_depth2_child(parent_clause=clause, child_title=c.title)
                ]
                if explicit_depth2:
                    force_split_by_subsections = True

            if ((len(subtree_text) <= int(self.cfg.max_section_chars)) and not force_split_by_subsections) or not indexable_children:
                out.append(
                    StructuredChunk(
                        chunk_id=str(uuid.uuid4()),
                        title=node.title,
                        section_path=path,
                        content=subtree_text,
                        page_start=page_start,
                        page_end=page_end,
                        chunk_type="text",
                        bbox=node.bbox,
                        metadata={
                            "source": "mineru_v2",
                            "title": node.title,
                            "section_path": path,
                            "page_number": page_start,
                            "page_end": page_end,
                            "chunk_type": "text",
                            "bbox": node.bbox,
                            "clause_no": derive_clause_no(node.title),
                        },
                    )
                )
                return out

            # Large section: split by subsection boundaries only
            for child in node.children:
                out.extend(self._emit_text_chunks(child, parent_path=path))
            return out

        for child in node.children:
            out.extend(self._emit_text_chunks(child, parent_path=path))

        return out

    def _collect_table_chunks(self, node: DocumentNode, parent_path: list[str]) -> list[StructuredChunk]:
        """Collect TABLE chunks from the whole subtree."""

        path = self._extend_path(parent_path, node)
        out: list[StructuredChunk] = []

        for t in node.tables:
            out.append(
                StructuredChunk(
                    chunk_id=str(uuid.uuid4()),
                    title=t.caption,
                    section_path=path + [t.caption],
                    content=self._format_table_chunk(caption=t.caption, html=t.html, footnotes=t.footnotes),
                    page_start=t.page_number,
                    page_end=t.page_number,
                    chunk_type="table",
                    bbox=t.bbox,
                    metadata={
                        "source": "mineru_v2",
                        "title": t.caption,
                        "section_path": path + [t.caption],
                        "page_number": t.page_number,
                        "chunk_type": "table",
                        "bbox": t.bbox,
                        "clause_no": "TABLE",
                    },
                )
            )

        for child in node.children:
            out.extend(self._collect_table_chunks(child, parent_path=path))

        return out

    @staticmethod
    def _is_indexable_section(node: DocumentNode) -> bool:
        title = (node.title or "").strip()
        if title in ("前言", "前 言"):
            return True
        return derive_clause_no(title) != "UNKNOWN"

    @staticmethod
    def _extend_path(parent_path: list[str], node: DocumentNode) -> list[str]:
        # Skip cover/meta titles (usually level 1) to keep section_path clean.
        if node.level <= 1:
            return list(parent_path)
        return parent_path + [node.title]

    @staticmethod
    def _is_depth2_child(parent_clause: str, child_title: str) -> bool:
        c = derive_clause_no(child_title)
        if c == "UNKNOWN":
            return False
        # depth-2 clause like 4.1
        if len(c.split(".")) != 2:
            return False
        return c.startswith(parent_clause + ".")

    def _render_subtree_text(self, node: DocumentNode) -> tuple[str, int, int]:
        parts: list[str] = [node.title]
        pages: list[int] = [node.page_start]

        for p in node.paragraphs:
            parts.append(p.text)
            pages.append(p.page_number)

        for child in node.children:
            child_text, s, e = self._render_subtree_text(child)
            parts.append(child_text)
            pages.extend([s, e])

        text = "\n\n".join([x for x in parts if x]).strip()
        page_start = min(pages) if pages else node.page_start
        page_end = max(pages) if pages else node.page_start
        return text, page_start, page_end

    @staticmethod
    def _format_table_chunk(caption: str, html: str, footnotes: list[str]) -> str:
        parts = []
        if caption:
            parts += ["[caption]", caption]
        if html:
            parts += ["[table]", html]
        if footnotes:
            parts += ["[footnote]"] + footnotes
        return "\n".join(parts).strip()

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal


logger = logging.getLogger(__name__)


MinerUV2BlockType = Literal[
    "title",
    "paragraph",
    "table",
    "page_header",
    "page_footer",
    "page_number",
]


@dataclass
class MinerUV2Block:
    page_number: int  # 1-based
    type: MinerUV2BlockType
    content: dict[str, Any]
    bbox: list[int] | None = None


@dataclass
class ParagraphItem:
    text: str
    page_number: int
    bbox: list[int] | None = None


@dataclass
class TableItem:
    caption: str
    html: str
    footnotes: list[str] = field(default_factory=list)
    page_number: int = 0
    bbox: list[int] | None = None


@dataclass
class DocumentNode:
    node_id: str
    title: str
    level: int
    page_start: int
    bbox: list[int] | None = None
    # True if created from MinerU 'title' block; False if promoted from paragraph.
    is_explicit_title: bool = True

    paragraphs: list[ParagraphItem] = field(default_factory=list)
    tables: list[TableItem] = field(default_factory=list)
    children: list["DocumentNode"] = field(default_factory=list)


@dataclass
class DocumentTree:
    document_id: str
    root: DocumentNode


class MinerUDocumentParser:
    """Parse MinerU content_list_v2.json and build a structure-aware document tree."""

    def __init__(self):
        self._node_seq = 0

    def load_blocks(self, content_list_v2_path: Path) -> list[MinerUV2Block]:
        raw = json.loads(content_list_v2_path.read_text(encoding="utf-8"))
        blocks: list[MinerUV2Block] = []

        # v2 structure: [ [page1 blocks], [page2 blocks], ... ]
        for page_idx, page_blocks in enumerate(raw):
            page_number = page_idx + 1
            for b in page_blocks:
                t = str(b.get("type") or "").strip()
                if not t:
                    continue
                bbox = b.get("bbox")
                blocks.append(
                    MinerUV2Block(
                        page_number=page_number,
                        type=t,  # type: ignore
                        content=b.get("content") or {},
                        bbox=bbox if isinstance(bbox, list) else None,
                    )
                )

        return blocks

    def build_tree(self, document_id: str, blocks: list[MinerUV2Block]) -> DocumentTree:
        root = DocumentNode(node_id="root", title="ROOT", level=0, page_start=1)
        stack: list[DocumentNode] = [root]

        for b in blocks:
            if b.type in ("page_header", "page_footer", "page_number"):
                continue

            if b.type == "title":
                title_text = _extract_title_text(b.content)
                if not title_text:
                    continue
                level = int(b.content.get("level") or 1)

                # Normalize levels based on clause depth when possible (MinerU levels can be noisy).
                clause = derive_clause_no(title_text)
                if clause != "UNKNOWN":
                    level = len(clause.split(".")) + 1

                self._push_title(
                    stack=stack,
                    title_text=title_text,
                    level=level,
                    page_number=b.page_number,
                    bbox=b.bbox,
                    explicit=True,
                )
                continue

            if b.type == "paragraph":
                text = _extract_paragraph_text(b.content)
                if not text:
                    continue

                # If MinerU merged a subsection heading into a paragraph (common in scanned standards),
                # promote it into a title node to preserve structure.
                promoted = _maybe_promote_paragraph_heading(text)
                if promoted is not None:
                    title_text, level = promoted
                    self._push_title(
                        stack=stack,
                        title_text=title_text,
                        level=level,
                        page_number=b.page_number,
                        bbox=b.bbox,
                        explicit=False,
                    )

                stack[-1].paragraphs.append(ParagraphItem(text=text, page_number=b.page_number, bbox=b.bbox))
                continue

            if b.type == "table":
                caption, html, footnotes = _extract_table_content(b.content)
                if not (caption or html or footnotes):
                    continue
                stack[-1].tables.append(
                    TableItem(
                        caption=caption or "表",
                        html=html or "",
                        footnotes=footnotes,
                        page_number=b.page_number,
                        bbox=b.bbox,
                    )
                )
                continue

        return DocumentTree(document_id=document_id, root=root)

    def _push_title(
        self,
        stack: list[DocumentNode],
        title_text: str,
        level: int,
        page_number: int,
        bbox: list[int] | None,
        explicit: bool,
    ) -> None:
        # Pop until parent level < current level
        while len(stack) > 1 and stack[-1].level >= level:
            stack.pop()

        parent = stack[-1]
        node = DocumentNode(
            node_id=self._next_node_id(),
            title=title_text,
            level=level,
            page_start=page_number,
            bbox=bbox,
            is_explicit_title=explicit,
        )
        parent.children.append(node)
        stack.append(node)

    def _next_node_id(self) -> str:
        self._node_seq += 1
        return f"sec-{self._node_seq}"


def _extract_title_text(content: dict[str, Any]) -> str:
    parts = []
    for x in (content.get("title_content") or []):
        if isinstance(x, dict):
            parts.append(str(x.get("content") or ""))
    return "".join(parts).strip()


def _extract_paragraph_text(content: dict[str, Any]) -> str:
    parts = []
    for x in (content.get("paragraph_content") or []):
        if isinstance(x, dict):
            parts.append(str(x.get("content") or ""))
    return "".join(parts).strip()


def _extract_table_content(content: dict[str, Any]) -> tuple[str, str, list[str]]:
    caption_parts = []
    for x in (content.get("table_caption") or []):
        if isinstance(x, dict):
            caption_parts.append(str(x.get("content") or ""))
    caption = "".join(caption_parts).strip()

    html = str(content.get("html") or "").strip()

    footnotes: list[str] = []
    for x in (content.get("table_footnote") or []):
        if isinstance(x, dict):
            t = str(x.get("content") or "").strip()
            if t:
                footnotes.append(t)

    return caption, html, footnotes


_CLAUSE_RE = re.compile(r"^(\d+(?:\.\d+)*)")


def derive_clause_no(title: str) -> str:
    """Derive clause number from section title like '4.1基本规则' -> '4.1'."""

    s = (title or "").strip().replace("．", ".")
    m = _CLAUSE_RE.match(s)
    if not m:
        return "UNKNOWN"
    c = m.group(1)
    # Avoid years like 2008
    if c.isdigit() and len(c) >= 4:
        return "UNKNOWN"
    return c


def _maybe_promote_paragraph_heading(text: str) -> tuple[str, int] | None:
    """Promote a clause-like paragraph start into a title.

    Many scanned standards have headings like '4.2xxx' merged into the first paragraph.
    We infer a pseudo-title and a level based on the clause number depth.
    """

    s = (text or "").strip().replace("．", ".")
    m = _CLAUSE_RE.match(s)
    if not m:
        return None

    clause = m.group(1)
    if clause.isdigit() and len(clause) >= 4:
        return None

    # Heuristic level mapping: '1' -> level 2, '4.2' -> level 3, '4.1.1' -> level 4
    level = len(clause.split(".")) + 1

    # Use text up to first punctuation as pseudo-title suffix.
    rest = s[len(clause) :].lstrip()
    suffix = rest
    for sep in ("，", "。", "；", ";", ":", "："):
        if sep in suffix:
            suffix = suffix.split(sep, 1)[0]
            break

    suffix = suffix.strip()
    # Keep title short to avoid using full paragraph as title.
    if len(suffix) > 20:
        suffix = suffix[:20]

    title = (clause + suffix).strip()
    return (title, level)

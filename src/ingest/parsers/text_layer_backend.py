from __future__ import annotations

import logging
from pathlib import Path

import fitz  # PyMuPDF

from src.domain.entities import DocumentBlock
from src.ingest.parsers.base import ParsedDocument, ParserBackend


logger = logging.getLogger(__name__)


class TextLayerParserBackend(ParserBackend):
    """Parse PDFs using the native text layer (no OCR).

    This backend exists to keep the ingestion fast/light for non-scanned PDFs.
    For scanned PDFs, use MinerU.
    """

    name = "text_layer"

    def __init__(self, artifacts_dir: Path):
        self.artifacts_dir = artifacts_dir

    def parse(
        self,
        pdf_path: str,
        document_id: str,
        version: str = "v1",
        max_pages: int = 0,
        render_dpi: int = 200,
    ) -> ParsedDocument:
        pdf = Path(pdf_path)
        doc = fitz.open(pdf)

        page_count = len(doc)
        logger.info(f"pdf_detect scanned=False pages={page_count} strategy=text_layer backend=text_layer")

        blocks: list[DocumentBlock] = []
        limit = page_count if max_pages <= 0 else min(page_count, max_pages)

        for page_idx in range(limit):
            page = doc.load_page(page_idx)
            text = (page.get_text("text") or "").strip()
            blocks.append(
                DocumentBlock(
                    block_id=f"p{page_idx+1}-text",
                    page=page_idx + 1,
                    block_type="TEXT",
                    text=text,
                    metadata={"source": "text_layer", "parser_backend": "text_layer"},
                )
            )

        doc.close()
        return ParsedDocument(
            document_id=document_id,
            version=version,
            pdf_path=str(pdf),
            page_count=page_count,
            blocks=blocks,
        )

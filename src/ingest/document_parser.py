from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

import fitz  # PyMuPDF

from src.ingest.parsers.base import MinerUOptions, ParsedDocument
from src.ingest.parsers import mineru_backend
from src.ingest.parsers.mineru_backend import MinerUParserBackend
from src.ingest.parsers.text_layer_backend import TextLayerParserBackend


logger = logging.getLogger(__name__)


class DocumentParser:
    """Orchestrator that selects a parser backend.

    Policy (MVP):
    - Scanned PDFs: use MinerU (OCR + table structure)
    - Non-scanned PDFs: use native text layer (no OCR)

    Backends:
    - mineru
    - text_layer

    Selection:
    - backend="auto": scanned -> mineru, else -> text_layer
    - backend="mineru": always mineru
    - backend="text_layer": always text_layer
    """

    def __init__(
        self,
        artifacts_dir: Path,
        backend: str = "auto",
        mineru_options: MinerUOptions | None = None,
    ):
        self.artifacts_dir = artifacts_dir
        self.backend = (backend or "auto").lower()
        self.mineru_options = mineru_options or MinerUOptions()

    def _scan_stats(self, pdf_path: str) -> dict:
        """Collect scan detection stats based on text-layer availability."""

        doc = fitz.open(pdf_path)
        try:
            sample_pages = min(len(doc), 3)
            per_page = [len(doc.load_page(i).get_text("text") or "") for i in range(sample_pages)]
            page_count = len(doc)
        finally:
            doc.close()

        total_chars = sum(per_page)
        max_chars = max(per_page) if per_page else 0

        return {
            "page_count": page_count,
            "sample_pages": sample_pages,
            "per_page_text_chars": per_page,
            "total_text_chars": total_chars,
            "max_page_text_chars": max_chars,
            "thresholds": {"max_page_ge": 50, "total_lt": 20},
        }

    def _is_scanned_pdf(self, stats: dict) -> bool:
        max_chars = int(stats.get("max_page_text_chars") or 0)
        total_chars = int(stats.get("total_text_chars") or 0)

        if max_chars >= 50:
            return False
        return total_chars < 20

    def _select_backend_for(self, scanned: bool):
        if self.backend == "mineru":
            return MinerUParserBackend(self.artifacts_dir, options=self.mineru_options)
        if self.backend in ("text_layer", "text", "txt"):
            return TextLayerParserBackend(self.artifacts_dir)

        # auto
        if scanned:
            if not mineru_backend.mineru_available(self.mineru_options.cli_path):
                raise RuntimeError(
                    "Scanned PDF detected but MinerU is not available. "
                    "Install MinerU or set ingest.mineru.cli_path to mineru.exe."
                )
            return MinerUParserBackend(self.artifacts_dir, options=self.mineru_options)

        return TextLayerParserBackend(self.artifacts_dir)

    def parse(
        self,
        pdf_path: str,
        document_id: str,
        version: str = "v1",
        max_pages: int = 0,
        render_dpi: int = 200,
    ) -> ParsedDocument:
        stats = self._scan_stats(pdf_path)
        scanned = self._is_scanned_pdf(stats) if self.backend == "auto" else False

        be = self._select_backend_for(scanned=scanned)

        logger.info(
            "pdf_detect scanned=%s pages=%s sample_pages=%s per_page_chars=%s total_chars=%s max_chars=%s thresholds=%s",
            scanned,
            stats.get("page_count"),
            stats.get("sample_pages"),
            stats.get("per_page_text_chars"),
            stats.get("total_text_chars"),
            stats.get("max_page_text_chars"),
            stats.get("thresholds"),
        )
        logger.info(f"parser_backend_selected backend={be.name} requested={self.backend}")

        # Persist a parse report for demo/debugging.
        try:
            out_dir = self.artifacts_dir / "ingest" / document_id
            out_dir.mkdir(parents=True, exist_ok=True)
            report = {
                "ts": datetime.utcnow().isoformat() + "Z",
                "pdf_path": pdf_path,
                "document_id": document_id,
                "version": version,
                "requested_backend": self.backend,
                "selected_backend": be.name,
                "scanned": scanned,
                "scan_stats": stats,
                "mineru": {
                    "cli_path": self.mineru_options.cli_path,
                    "api_url": self.mineru_options.api_url,
                    "backend": self.mineru_options.backend,
                    "method": self.mineru_options.method,
                    "lang": self.mineru_options.lang,
                    "enable_table": self.mineru_options.enable_table,
                    "enable_formula": self.mineru_options.enable_formula,
                },
            }
            (out_dir / "parse_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            logger.warning(f"parse_report_write_failed err={e}")

        return be.parse(
            pdf_path=pdf_path,
            document_id=document_id,
            version=version,
            max_pages=max_pages,
            render_dpi=render_dpi,
        )

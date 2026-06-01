from __future__ import annotations

import json
from pathlib import Path


class _Page:
    def __init__(self, text: str):
        self._text = text

    def get_text(self, kind: str):
        assert kind == "text"
        return self._text


class _Doc:
    def __init__(self, pages):
        self._pages = pages

    def __len__(self):
        return len(self._pages)

    def load_page(self, i: int):
        return self._pages[i]

    def close(self):
        return None


def test_parse_writes_scan_report(tmp_path: Path, monkeypatch):
    from src.ingest.document_parser import DocumentParser

    # scanned: text layer almost empty
    doc = _Doc([_Page(""), _Page(""), _Page("")])
    monkeypatch.setattr("src.ingest.document_parser.fitz.open", lambda _: doc)

    # stub mineru to avoid running actual CLI
    class _Backend:
        name = "mineru"

        def parse(self, **kwargs):
            from src.ingest.parsers.base import ParsedDocument
            return ParsedDocument(document_id="d", version="v1", pdf_path="x", page_count=3, blocks=[])

    p = DocumentParser(artifacts_dir=tmp_path, backend="auto")
    monkeypatch.setattr(p, "_select_backend_for", lambda scanned: _Backend())

    _ = p.parse(pdf_path=str(tmp_path / "x.pdf"), document_id="d")

    report = tmp_path / "ingest" / "d" / "parse_report.json"
    assert report.exists()
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["document_id"] == "d"
    assert data["scanned"] is True
    assert "scan_stats" in data

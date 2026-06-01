from __future__ import annotations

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


def test_text_layer_backend_parses_pages(monkeypatch, tmp_path: Path):
    from src.ingest.parsers.text_layer_backend import TextLayerParserBackend

    doc = _Doc([_Page("hello"), _Page("world")])
    monkeypatch.setattr("src.ingest.parsers.text_layer_backend.fitz.open", lambda _: doc)

    be = TextLayerParserBackend(artifacts_dir=tmp_path)
    parsed = be.parse(pdf_path=str(tmp_path / "x.pdf"), document_id="d")

    assert parsed.page_count == 2
    assert len(parsed.blocks) == 2
    assert parsed.blocks[0].text == "hello"
    assert parsed.blocks[0].metadata.get("parser_backend") == "text_layer"

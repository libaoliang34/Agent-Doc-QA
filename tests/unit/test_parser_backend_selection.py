from __future__ import annotations

from pathlib import Path

import pytest

from src.ingest.document_parser import DocumentParser


def test_parser_backend_auto_uses_text_layer_for_non_scanned(monkeypatch: pytest.MonkeyPatch):
    # Force mineru_available() to be False.
    from src.ingest.parsers import mineru_backend

    monkeypatch.setattr(mineru_backend, "mineru_available", lambda *_args, **_kwargs: False)

    p = DocumentParser(artifacts_dir=Path("artifacts"), backend="auto")
    be = p._select_backend_for(scanned=False)
    assert be.name == "text_layer"


def test_parser_backend_auto_scanned_requires_mineru(monkeypatch: pytest.MonkeyPatch):
    from src.ingest.parsers import mineru_backend

    monkeypatch.setattr(mineru_backend, "mineru_available", lambda *_args, **_kwargs: False)

    p = DocumentParser(artifacts_dir=Path("artifacts"), backend="auto")
    with pytest.raises(RuntimeError):
        p._select_backend_for(scanned=True)


def test_parser_backend_mineru_requires_mineru(monkeypatch: pytest.MonkeyPatch):
    from src.ingest.parsers import mineru_backend

    monkeypatch.setattr(mineru_backend, "mineru_available", lambda *_args, **_kwargs: False)

    p = DocumentParser(artifacts_dir=Path("artifacts"), backend="mineru")
    # Backend object can be created, but parse should fail due to missing CLI.
    be = p._select_backend_for(scanned=True)
    with pytest.raises(RuntimeError):
        be.parse(pdf_path="x.pdf", document_id="d1")

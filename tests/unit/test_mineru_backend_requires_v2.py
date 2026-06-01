from __future__ import annotations

from pathlib import Path

import pytest

from src.ingest.parsers.mineru_backend import MinerUParserBackend


def test_mineru_backend_requires_content_list_v2(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    # Avoid calling the real mineru CLI
    monkeypatch.setattr("src.ingest.parsers.mineru_backend.mineru_available", lambda *_a, **_kw: True)
    monkeypatch.setattr(MinerUParserBackend, "_run_mineru", lambda *_a, **_kw: None)

    be = MinerUParserBackend(artifacts_dir=tmp_path)

    with pytest.raises(RuntimeError):
        be.parse(pdf_path=str(tmp_path / "x.pdf"), document_id="d1")

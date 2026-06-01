from __future__ import annotations

import json
from pathlib import Path


def test_rewrite_json_utf8_no_ascii(tmp_path: Path):
    from src.ingest.index_builder import _rewrite_json_utf8_no_ascii

    p = tmp_path / "x.json"
    # Write with escaped unicode first
    p.write_text(json.dumps({"t": "中文"}, ensure_ascii=True), encoding="utf-8")
    assert "\\u" in p.read_text(encoding="utf-8")

    _rewrite_json_utf8_no_ascii(p)

    s = p.read_text(encoding="utf-8")
    assert "中文" in s
    assert "\\u" not in s

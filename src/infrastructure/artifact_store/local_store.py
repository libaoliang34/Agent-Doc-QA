from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class LocalArtifactStore:
    def __init__(self, root_dir: Path):
        self.root_dir = root_dir

    def ensure(self) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def write_text(self, rel_path: str, content: str) -> Path:
        path = self.root_dir / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def write_json(self, rel_path: str, obj: Any) -> Path:
        path = self.root_dir / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

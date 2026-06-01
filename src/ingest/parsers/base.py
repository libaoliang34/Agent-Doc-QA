from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from src.domain.entities import DocumentBlock


@dataclass
class ParsedDocument:
    document_id: str
    version: str
    pdf_path: str
    page_count: int
    blocks: list[DocumentBlock]
    # Extra backend-specific data (e.g., mineru v2 path) for downstream chunkers.
    metadata: dict[str, Any] = field(default_factory=dict)


class ParserBackend(Protocol):
    name: str

    def parse(
        self,
        pdf_path: str,
        document_id: str,
        version: str = "v1",
        max_pages: int = 0,
        render_dpi: int = 200,
    ) -> ParsedDocument:
        ...


@dataclass
class MinerUOptions:
    # When running MinerU in a separate venv, point cli_path to that env's mineru.exe
    cli_path: str = "mineru"
    api_url: str = ""  # optional: use a pre-started mineru-api service

    backend: str = "pipeline"  # pipeline supports pure CPU
    method: str = "auto"  # auto|txt|ocr
    lang: str = "ch"
    enable_table: bool = True
    enable_formula: bool = False

    def to_cli_args(self) -> list[str]:
        args = []
        if self.api_url:
            args += ["--api-url", self.api_url]

        args += ["-b", self.backend, "-m", self.method, "-l", self.lang]
        args += ["-t", "true" if self.enable_table else "false"]
        args += ["-f", "true" if self.enable_formula else "false"]
        return args


def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)

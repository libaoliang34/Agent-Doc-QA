from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

from src.ingest.parsers.base import MinerUOptions, ParsedDocument, ParserBackend, ensure_dir


logger = logging.getLogger(__name__)


def _resolve_mineru_cli(cli_path: str) -> str | None:
    """Resolve mineru CLI path.

    Order:
    1) explicit path
    2) PATH lookup
    3) same directory as current python executable (venv Scripts)
    """

    p = (cli_path or "").strip()
    if p and Path(p).exists():
        return p

    name = p or "mineru"
    which = shutil.which(name)
    if which:
        return which

    # When running via .venv\Scripts\python.exe, mineru.exe typically lives next to it.
    candidate = Path(sys.executable).parent / "mineru.exe"
    if candidate.exists():
        return str(candidate)

    return None


def mineru_available(cli_path: str = "") -> bool:
    return _resolve_mineru_cli(cli_path) is not None


class MinerUParserBackend(ParserBackend):
    name = "mineru"

    def __init__(self, artifacts_dir: Path, options: MinerUOptions | None = None):
        self.artifacts_dir = artifacts_dir
        self.options = options or MinerUOptions()

    def _run_mineru(self, pdf_path: str, out_dir: Path, max_pages: int = 0) -> None:
        # MinerU uses 0-based page range. end is inclusive.
        cli = _resolve_mineru_cli(self.options.cli_path)
        if not cli:
            raise RuntimeError(
                "MinerU CLI not found. Set ingest.mineru.cli_path to an absolute mineru.exe path, "
                "or ensure mineru is on PATH."
            )

        args = [cli, "-p", pdf_path, "-o", str(out_dir)]
        args += self.options.to_cli_args()
        if max_pages and max_pages > 0:
            args += ["-s", "0", "-e", str(max_pages - 1)]

        logger.info(
            f"mineru_run backend={self.options.backend} method={self.options.method} lang={self.options.lang} "
            f"table={self.options.enable_table} formula={self.options.enable_formula}"
        )
        # Ensure venv Scripts is on PATH so mineru can locate its companion binaries.
        env = os.environ.copy()
        scripts_dir = str(Path(sys.executable).parent)
        env["PATH"] = scripts_dir + ";" + env.get("PATH", "")

        proc = subprocess.run(args, capture_output=True, text=True, env=env)
        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()[-2000:]
            stdout = (proc.stdout or "").strip()[-2000:]

            hint = ""
            low = stderr.lower()
            if "onnxruntime" in low and "dll" in low:
                hint = (
                    " | hint=onnxruntime_dll_failed "
                    "(try: install Microsoft VC++ Redistributable 2015-2022, "
                    "or run MinerU in a separate venv and set ingest.mineru.cli_path to that mineru.exe, "
                    "or start mineru-api in another env and set ingest.mineru.api_url)"
                )

            raise RuntimeError(
                f"MinerU failed (rc={proc.returncode}). stdout_tail={stdout} stderr_tail={stderr}{hint}"
            )

    def _find_content_list_v2(self, out_dir: Path, pdf_path: str) -> Path | None:
        # Common outputs include: {stem}_content_list_v2.json
        stem = Path(pdf_path).stem
        candidates = list(out_dir.rglob(f"{stem}*_content_list_v2.json"))
        if not candidates:
            candidates = list(out_dir.rglob("*_content_list_v2.json"))
        if not candidates:
            return None
        candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return candidates[0]


    def parse(
        self,
        pdf_path: str,
        document_id: str,
        version: str = "v1",
        max_pages: int = 0,
        render_dpi: int = 200,
    ) -> ParsedDocument:
        if not mineru_available(self.options.cli_path):
            raise RuntimeError(
                "MinerU backend requested but MinerU CLI was not found. "
                "Either install MinerU (example): pip install -U \"mineru[all]\" "
                "or set ingest.mineru.cli_path to the mineru.exe path from another environment."
            )

        # Keep MinerU outputs separate for inspection.
        out_dir = self.artifacts_dir / "ingest" / document_id / "mineru"
        ensure_dir(out_dir)

        self._run_mineru(pdf_path=pdf_path, out_dir=out_dir, max_pages=max_pages)

        content_list_v2 = self._find_content_list_v2(out_dir=out_dir, pdf_path=pdf_path)
        if content_list_v2 is None:
            raise RuntimeError("MinerU output not found: *_content_list_v2.json is missing")

        # v2 primary path: keep blocks minimal (downstream chunker uses v2 as source of truth)
        raw = json.loads(content_list_v2.read_text(encoding="utf-8"))
        page_count = len(raw) if isinstance(raw, list) else 0
        logger.info(f"pdf_detect scanned=unknown pages={page_count} strategy=mineru backend=mineru")
        return ParsedDocument(
            document_id=document_id,
            version=version,
            pdf_path=str(pdf_path),
            page_count=page_count,
            blocks=[],
            metadata={"parser_backend": "mineru", "mineru_content_list_v2": str(content_list_v2)},
        )

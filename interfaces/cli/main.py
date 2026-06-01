from __future__ import annotations

import json
import sys
from pathlib import Path

import typer

# Ensure UTF-8 output on Windows terminals.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from src.adapters.llm.factory import build_embedding, build_llm
from src.application.ingest_service import IngestService
from src.ingest.parsers.base import MinerUOptions
from src.application.qa_service import QAService
from src.evaluation.runner import run_eval
from src.observability.logger import setup_logging
from src.shared.config import load_config


app = typer.Typer(add_completion=False)


@app.command()
def ingest(
    pdf: str = typer.Option(..., help="PDF path"),
    doc_id: str = typer.Option(..., help="Document ID"),
    domain: str = typer.Option("standard", help="Domain profile name"),
    parser_backend: str = typer.Option("", help="Parser backend: auto|mineru|text_layer (override config)"),
    force_reindex: bool = typer.Option(False, help="Rebuild index"),
):
    cfg = load_config()
    setup_logging(cfg.raw.get("app", {}).get("log_level", "INFO"))

    emb = build_embedding(cfg)

    require_faiss = bool(cfg.raw.get("retrieval", {}).get("require_faiss", True))
    backend = (parser_backend or str(cfg.raw.get("ingest", {}).get("parser_backend", "auto"))).strip() or "auto"

    mineru_cfg = cfg.raw.get("ingest", {}).get("mineru", {}) or {}
    mineru_opts = MinerUOptions(
        cli_path=str(mineru_cfg.get("cli_path") or "mineru"),
        api_url=str(mineru_cfg.get("api_url") or ""),
        backend=str(mineru_cfg.get("backend") or "pipeline"),
        method=str(mineru_cfg.get("method") or "auto"),
        lang=str(mineru_cfg.get("lang") or "ch"),
        enable_table=bool(mineru_cfg.get("enable_table") if "enable_table" in mineru_cfg else True),
        enable_formula=bool(mineru_cfg.get("enable_formula") if "enable_formula" in mineru_cfg else False),
    )

    service = IngestService(
        artifacts_dir=cfg.artifacts_dir,
        embedding_adapter=emb,
        require_faiss=require_faiss,
        parser_backend=backend,
        mineru_options=mineru_opts,
    )
    profile_path = f"config\\domain_profiles\\{domain}.yaml"
    res = service.ingest(pdf_path=pdf, doc_id=doc_id, domain_profile_path=profile_path)

    typer.echo(json.dumps({"index_dir": str(res.index_dir), "used_faiss": res.used_faiss}, ensure_ascii=False, indent=2))


@app.command()
def ask(
    doc_id: str = typer.Option(..., help="Document ID"),
    question: str = typer.Option(..., help="Question"),
    debug: bool = typer.Option(False, help="Debug output"),
):
    cfg = load_config()
    setup_logging(cfg.raw.get("app", {}).get("log_level", "INFO"))

    llm = build_llm(cfg)
    emb = build_embedding(cfg)

    qa = QAService(artifacts_dir=cfg.artifacts_dir, llm=llm, embedding_adapter=emb)
    ans = qa.ask(doc_id=doc_id, question=question, debug=debug)

    # Dataclasses -> dict best-effort
    out = {
        "trace_id": ans.trace_id,
        "question_id": ans.question_id,
        "answer": ans.answer,
        "citations": [c.__dict__ for c in ans.citations],
        "verification": ans.verification.__dict__,
        "debug": ans.debug,
    }
    typer.echo(json.dumps(out, ensure_ascii=False, indent=2))


@app.command()
def eval(
    doc_id: str = typer.Option(..., help="Document ID"),
    dataset: str = typer.Option("evaluation\\golden_dataset.jsonl", help="Dataset path"),
):
    cfg = load_config()
    setup_logging(cfg.raw.get("app", {}).get("log_level", "INFO"))

    llm = build_llm(cfg)
    emb = build_embedding(cfg)

    qa = QAService(artifacts_dir=cfg.artifacts_dir, llm=llm, embedding_adapter=emb)
    report = run_eval(qa=qa, doc_id=doc_id, dataset_path=Path(dataset))
    typer.echo(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    app()

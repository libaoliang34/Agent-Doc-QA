from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from src.adapters.llm.factory import build_embedding
from src.application.ingest_service import IngestService
from src.ingest.parsers.base import MinerUOptions
from src.shared.config import load_config


router = APIRouter(tags=["ingest"])


class IngestRequest(BaseModel):
    pdf_path: str
    doc_id: str
    domain: str = "standard"
    parser_backend: str | None = None


@router.post("/ingest")
def ingest(req: IngestRequest):
    cfg = load_config()
    emb = build_embedding(cfg)

    require_faiss = bool(cfg.raw.get("retrieval", {}).get("require_faiss", True))
    backend = (req.parser_backend or str(cfg.raw.get("ingest", {}).get("parser_backend", "auto"))).strip() or "auto"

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
    profile_path = f"config\\domain_profiles\\{req.domain}.yaml"
    res = service.ingest(pdf_path=req.pdf_path, doc_id=req.doc_id, domain_profile_path=profile_path)

    return {"index_dir": str(res.index_dir), "used_faiss": res.used_faiss}

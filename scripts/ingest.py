from __future__ import annotations

import argparse

from src.adapters.llm.factory import build_embedding
from src.application.ingest_service import IngestService
from src.ingest.parsers.base import MinerUOptions
from src.observability.logger import setup_logging
from src.shared.config import load_config


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--doc-id", required=True)
    parser.add_argument("--domain", default="standard")
    parser.add_argument("--max-pages", type=int, default=0)
    args = parser.parse_args()

    cfg = load_config()
    setup_logging(cfg.raw.get("app", {}).get("log_level", "INFO"))

    emb = build_embedding(cfg)

    require_faiss = bool(cfg.raw.get("retrieval", {}).get("require_faiss", True))
    backend = str(cfg.raw.get("ingest", {}).get("parser_backend", "auto")).strip() or "auto"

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
    profile_path = f"config\\domain_profiles\\{args.domain}.yaml"
    res = service.ingest(pdf_path=args.pdf, doc_id=args.doc_id, domain_profile_path=profile_path, max_pages=args.max_pages)

    print({"index_dir": str(res.index_dir), "used_faiss": res.used_faiss})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

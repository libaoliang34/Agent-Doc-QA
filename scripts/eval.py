from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.adapters.llm.factory import build_embedding, build_llm
from src.application.qa_service import QAService
from src.evaluation.runner import run_eval
from src.observability.logger import setup_logging
from src.shared.config import load_config


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc-id", required=True)
    parser.add_argument("--dataset", default="evaluation\\golden_dataset.jsonl")
    args = parser.parse_args()

    cfg = load_config()
    setup_logging(cfg.raw.get("app", {}).get("log_level", "INFO"))

    llm = build_llm(cfg)
    emb = build_embedding(cfg)

    qa = QAService(artifacts_dir=cfg.artifacts_dir, llm=llm, embedding_adapter=emb)
    report = run_eval(qa=qa, doc_id=args.doc_id, dataset_path=Path(args.dataset))

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

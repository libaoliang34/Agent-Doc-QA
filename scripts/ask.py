from __future__ import annotations

import argparse
import json

from src.adapters.llm.factory import build_embedding, build_llm
from src.application.qa_service import QAService
from src.observability.logger import setup_logging
from src.shared.config import load_config


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc-id", required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    cfg = load_config()
    setup_logging(cfg.raw.get("app", {}).get("log_level", "INFO"))

    llm = build_llm(cfg)
    emb = build_embedding(cfg)

    qa = QAService(artifacts_dir=cfg.artifacts_dir, llm=llm, embedding_adapter=emb)
    ans = qa.ask(doc_id=args.doc_id, question=args.question, debug=args.debug)

    out = {
        "trace_id": ans.trace_id,
        "question_id": ans.question_id,
        "answer": ans.answer,
        "citations": [c.__dict__ for c in ans.citations],
        "verification": ans.verification.__dict__,
        "debug": ans.debug,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

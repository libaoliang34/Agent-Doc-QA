from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.adapters.llm.factory import build_embedding, build_llm
from src.application.qa_service import QAService
from src.observability.logger import setup_logging
from src.shared.config import load_config


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc-id", required=True)
    parser.add_argument("--dataset", default="evaluation\\golden_dataset.jsonl")
    parser.add_argument("--output", default="artifacts\\demo\\demo_output.md")
    args = parser.parse_args()

    cfg = load_config()
    setup_logging(cfg.raw.get("app", {}).get("log_level", "INFO"))

    llm = build_llm(cfg)
    emb = build_embedding(cfg)

    qa = QAService(artifacts_dir=cfg.artifacts_dir, llm=llm, embedding_adapter=emb)

    items = [json.loads(l) for l in Path(args.dataset).read_text(encoding="utf-8").splitlines() if l.strip()]

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = ["# Demo Output\n"]
    for it in items:
        q = it["question"]
        lines.append(f"## {it.get('id','')}\n")
        lines.append(f"**Question**: {q}\n")

        ans = qa.ask(doc_id=args.doc_id, question=q, debug=False)
        lines.append("**Answer**:\n")
        lines.append(f"{ans.answer}\n")

        lines.append("**Verification**:\n")
        lines.append(f"- status: {ans.verification.status}\n")
        lines.append(f"- hallucination_risk: {ans.verification.hallucination_risk}\n")
        lines.append(f"- should_refuse: {ans.verification.should_refuse}\n")
        if ans.verification.reasons:
            lines.append(f"- reasons: {', '.join(ans.verification.reasons)}\n")

        lines.append("**Citations**:\n")
        for c in ans.citations:
            lines.append(f"- p{c.page} clause={c.clause} chunk={c.chunk_id}: {c.snippet}\n")

        lines.append("\n---\n")

    out_path.write_text("\n".join(lines), encoding="utf-8")
    print({"demo_output": str(out_path)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

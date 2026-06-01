from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from src.adapters.llm.factory import build_embedding, build_llm
from src.application.qa_service import QAService
from src.shared.config import load_config


router = APIRouter(tags=["qa"])


class AskRequest(BaseModel):
    doc_id: str
    question: str
    debug: bool = False


@router.post("/ask")
def ask(req: AskRequest):
    cfg = load_config()
    llm = build_llm(cfg)
    emb = build_embedding(cfg)

    qa = QAService(artifacts_dir=cfg.artifacts_dir, llm=llm, embedding_adapter=emb)
    ans = qa.ask(doc_id=req.doc_id, question=req.question, debug=req.debug)

    return {
        "trace_id": ans.trace_id,
        "question_id": ans.question_id,
        "answer": ans.answer,
        "citations": [c.__dict__ for c in ans.citations],
        "verification": ans.verification.__dict__,
        "debug": ans.debug,
    }

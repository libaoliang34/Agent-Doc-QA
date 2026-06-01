from __future__ import annotations

from pathlib import Path

from src.adapters.llm.base import LLMAdapter
from src.domain.entities import AnswerDTO
from src.observability.tracer import new_question_id, new_trace_id
from src.infrastructure.registry.sqlite_registry import SqliteRegistry
from src.shared.config import load_config
from src.workflows.qa_graph import build_qa_graph


class QAService:
    def __init__(self, artifacts_dir: Path, llm: LLMAdapter, embedding_adapter):
        self.artifacts_dir = artifacts_dir
        self.llm = llm
        self.embedding_adapter = embedding_adapter

    def ask(self, doc_id: str, question: str, debug: bool = False) -> AnswerDTO:
        trace_id = new_trace_id()
        question_id = new_question_id()

        cfg = load_config()

        # Prefer the document domain decided at ingest time (stored in registry).
        doc_domain = None
        try:
            reg = SqliteRegistry(self.artifacts_dir / "registry.sqlite")
            item = reg.get(doc_id)
            doc_domain = item.domain if item else None
        except Exception:
            doc_domain = None

        graph = build_qa_graph(
            artifacts_dir=self.artifacts_dir,
            doc_id=doc_id,
            llm=self.llm,
            embedding_adapter=self.embedding_adapter,
            cfg=cfg.raw,
        )

        result: AnswerDTO = graph.invoke({
            "trace_id": trace_id,
            "question_id": question_id,
            "question": question,
            "domain": doc_domain,
            "retry_count": 0,
            "debug": {"enabled": debug, "doc_domain": doc_domain},
        })
        return result

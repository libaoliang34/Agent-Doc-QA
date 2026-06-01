from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

import yaml
from functools import lru_cache

from langgraph.graph import END, StateGraph

from src.adapters.llm.base import LLMAdapter
from src.agents.answer_agent import generate_answer
from src.agents.domain_router_agent import route_domain
from src.agents.planner_agent import plan_question
from src.agents.retrieval_agent import RetrievalAgent
from src.agents.verification_agent import VerificationConfig, VerificationPipeline
from src.domain.entities import AnswerDTO


class QuestionState(TypedDict, total=False):
    trace_id: str
    question_id: str
    question: str
    domain: str
    sub_questions: list[str]
    evidences: list[Any]
    answer: str
    citations: list[Any]
    verification: Any
    retry_count: int
    debug: dict


@dataclass
class QADeps:
    artifacts_dir: Path
    doc_id: str
    llm: LLMAdapter
    embedding_adapter: Any


@lru_cache(maxsize=32)
def _load_numeric_unit_patterns_cached(domain: str) -> list[str] | None:
    # Best-effort: domain profile is optional at runtime.
    try:
        repo_root = Path(__file__).resolve().parents[2]
        p = repo_root / "config" / "domain_profiles" / f"{domain}.yaml"
        if not p.exists():
            return None
        profile = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        return (profile.get("verification") or {}).get("numeric_unit_patterns")
    except Exception:
        return None


def build_qa_graph(artifacts_dir: Path, doc_id: str, llm: LLMAdapter, embedding_adapter: Any, cfg: dict[str, Any] | None = None):
    deps = QADeps(artifacts_dir=artifacts_dir, doc_id=doc_id, llm=llm, embedding_adapter=embedding_adapter)

    cfg = cfg or {}
    retrieval_cfg = cfg.get("retrieval") or {}
    verification_cfg = cfg.get("verification") or {}

    retrieval_top_k = int(retrieval_cfg.get("top_k") or 8)
    retrieval_fusion_top_k = int(retrieval_cfg.get("fusion_top_k") or 30)
    enable_bm25 = bool(retrieval_cfg.get("enable_bm25") if "enable_bm25" in retrieval_cfg else True)


    min_citations = int(verification_cfg.get("min_citations") or 1)
    numeric_unit_required = bool(verification_cfg.get("numeric_unit_required") if "numeric_unit_required" in verification_cfg else True)
    max_retries = int(verification_cfg.get("max_retries") or 2)


    def _route(state: QuestionState) -> QuestionState:
        # Prefer document domain (persisted at ingest time); question-based routing is a fallback.
        if not state.get("domain"):
            state["domain"] = route_domain(state["question"])
            state.setdefault("debug", {}).update({"domain_routing": {"source": "question", "domain": state["domain"]}})
        else:
            state.setdefault("debug", {}).update({"domain_routing": {"source": "document", "domain": state["domain"]}})
        return state

    def _plan(state: QuestionState) -> QuestionState:
        plan = plan_question(deps.llm, state["question"])
        state["sub_questions"] = plan.sub_questions
        return state

    # Cache retrieval agent within a single graph run to avoid re-loading index and rebuilding BM25.
    retrieval_agent = RetrievalAgent(
        artifacts_dir=deps.artifacts_dir,
        doc_id=deps.doc_id,
        embedding_adapter=deps.embedding_adapter,
        fusion_top_k=retrieval_fusion_top_k,
    )

    def _retrieve(state: QuestionState) -> QuestionState:
        queries = state.get("sub_questions") or [state["question"]]
        merged = {}
        debug_items = []
        for q in queries:
            r = retrieval_agent.retrieve(query=q, top_k=retrieval_top_k, enable_bm25=enable_bm25, fusion_top_k=retrieval_fusion_top_k)
            debug_items.append({"query": q, **r.debug})
            for ev in r.evidences:
                # Deduplicate by node_id
                if ev.node_id not in merged or ev.score > merged[ev.node_id].score:
                    merged[ev.node_id] = ev

        evidences = sorted(merged.values(), key=lambda e: e.score, reverse=True)[:retrieval_top_k]
        state["evidences"] = evidences
        state.setdefault("debug", {}).update({"retrieval": debug_items})
        return state

    def _generate(state: QuestionState) -> QuestionState:
        draft = generate_answer(
            llm=deps.llm,
            doc_id=deps.doc_id,
            version="v1",
            question=state["question"],
            evidences=state.get("evidences") or [],
        )
        state["answer"] = draft.answer
        state["citations"] = draft.citations
        return state

    def _verify(state: QuestionState) -> QuestionState:
        patterns = _load_numeric_unit_patterns_cached(state.get("domain") or "standard")
        vp = VerificationPipeline(VerificationConfig(
            min_citations=min_citations,
            numeric_unit_required=numeric_unit_required,
            numeric_unit_patterns=patterns,
        ))
        v = vp.verify(question=state.get("question") or "", answer=state.get("answer") or "", citations=state.get("citations") or [])
        state["verification"] = v

        # Update retry counter for the RETRY loop
        if v.status == "RETRY":
            state["retry_count"] = int(state.get("retry_count") or 0) + 1

        return state

    def _route_on_verify(state: QuestionState) -> str:
        v = state.get("verification")
        retry = int(state.get("retry_count") or 0)
        if v.status == "PASS":
            return "complete"
        if v.status == "RETRY" and retry < max_retries:
            return "retry"
        return "refuse"

    def _complete(state: QuestionState) -> AnswerDTO:
        return AnswerDTO(
            trace_id=state["trace_id"],
            question_id=state["question_id"],
            answer=state.get("answer") or "",
            citations=state.get("citations") or [],
            verification=state.get("verification"),
            debug=state.get("debug") or {},
        )

    def _refuse(state: QuestionState) -> AnswerDTO:
        v = state.get("verification")
        # Mark refusal in verification
        v.should_refuse = True
        v.status = "REJECT"
        return AnswerDTO(
            trace_id=state["trace_id"],
            question_id=state["question_id"],
            answer="无法从文档中找到足够依据回答该问题。",
            citations=state.get("citations") or [],
            verification=v,
            debug=state.get("debug") or {},
        )

    graph = StateGraph(QuestionState)
    graph.add_node("route_domain", _route)
    graph.add_node("plan", _plan)
    graph.add_node("retrieve", _retrieve)
    graph.add_node("generate", _generate)
    graph.add_node("verify", _verify)

    graph.set_entry_point("route_domain")
    graph.add_edge("route_domain", "plan")
    graph.add_edge("plan", "retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", "verify")

    graph.add_conditional_edges(
        "verify",
        _route_on_verify,
        {
            "complete": END,
            "retry": "retrieve",
            "refuse": END,
        },
    )

    compiled = graph.compile()

    # Wrap compiled graph to always return AnswerDTO
    class _Runner:
        def invoke(self, state: dict[str, Any]) -> AnswerDTO:
            out = compiled.invoke(state)
            # END returns state dict; we need to format as AnswerDTO
            if isinstance(out, dict):
                if out.get("verification") and out["verification"].status == "PASS":
                    return _complete(out)
                return _refuse(out)
            return out

    return _Runner()

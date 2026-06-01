from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.adapters.llm.base import EmbeddingAdapter
from src.retrieval.llamaindex_layer import LlamaIndexRetrievalLayer, RetrievedEvidence


@dataclass
class RetrievalResult:
    evidences: list[RetrievedEvidence]
    debug: dict


class RetrievalAgent:
    def __init__(
        self,
        artifacts_dir: Path,
        doc_id: str,
        embedding_adapter: EmbeddingAdapter,
        fusion_top_k: int = 30,
    ):
        self.index_dir = artifacts_dir / "index" / doc_id
        self.fusion_top_k = int(fusion_top_k or 30)
        self.layer = LlamaIndexRetrievalLayer(
            index_dir=self.index_dir,
            embedding_adapter=embedding_adapter,
            fusion_top_k=self.fusion_top_k,
        )

    def retrieve(
        self,
        query: str,
        top_k: int = 8,
        enable_bm25: bool = True,
        fusion_top_k: int | None = None,
    ) -> RetrievalResult:
        candidate_k = int(fusion_top_k or self.fusion_top_k)
        candidates, trace = self.layer.retrieve(query=query, top_k=candidate_k, enable_bm25=enable_bm25)

        # No extra reranker: final ranking is RRF fused score.
        evidences = list(candidates)[: int(top_k or 8)]

        debug = {
            "enable_bm25": bool(enable_bm25),
            "candidates": len(candidates),
            "candidate_k": candidate_k,
            **(trace or {}),
        }
        return RetrievalResult(evidences=evidences, debug=debug)

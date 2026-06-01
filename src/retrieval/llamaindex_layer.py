from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from llama_index.core import Settings, StorageContext, load_index_from_storage
from llama_index.core.schema import NodeWithScore

from src.adapters.llm.base import EmbeddingAdapter
from src.retrieval.openai_embed_model import OpenAICompatibleEmbeddingModel


logger = logging.getLogger(__name__)


def _reciprocal_rank_fusion(hits: list[list[NodeWithScore]], top_k: int, rrf_k: int = 60) -> list[NodeWithScore]:
    """Fuse multiple ranked lists using Reciprocal Rank Fusion (RRF).

    This avoids directly mixing BM25 and vector raw scores.
    """

    scores: dict[str, float] = {}
    node_map: dict[str, Any] = {}

    for lst in hits:
        for rank, h in enumerate(lst, start=1):
            nid = h.node.node_id
            scores[nid] = scores.get(nid, 0.0) + (1.0 / (rrf_k + rank))
            node_map[nid] = h.node

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
    out: list[NodeWithScore] = []
    for nid, s in ranked:
        out.append(NodeWithScore(node=node_map[nid], score=float(s)))
    return out


@dataclass
class RetrievedEvidence:
    node_id: str
    score: float
    text: str
    metadata: dict[str, Any]


def _looks_like_faiss_index_file(p: Path) -> bool:
    """Detect FAISS binary index files.

    Some LlamaIndex versions persist FAISS index bytes into a file named
    `default__vector_store.json` (despite the extension). That file starts
    with the magic header `IxFI`.
    """

    try:
        if not p.exists() or p.stat().st_size < 16:
            return False
        head = p.open("rb").read(4)
        return head == b"IxFI"
    except Exception:
        return False


class LlamaIndexRetrievalLayer:
    """Hybrid retrieval over a persisted LlamaIndex index.

    Baseline (kept minimal for maintainability):
    - Vector retriever (FAISS)
    - BM25 retriever (LlamaIndex)
    - Fusion: Reciprocal Rank Fusion (RRF)

    Notes:
    - Retrieval is deterministic (no LLM-in-the-loop during retrieval).
    - Ranking is RRF fusion only (no extra reranker step).
    """

    def __init__(self, index_dir: Path, embedding_adapter: EmbeddingAdapter, fusion_top_k: int = 30):
        self.index_dir = index_dir
        self.embedding_adapter = embedding_adapter
        self.fusion_top_k = int(fusion_top_k or 30)

        Settings.embed_model = OpenAICompatibleEmbeddingModel(self.embedding_adapter)

        storage_context = self._load_storage_context(index_dir)
        self.index = load_index_from_storage(storage_context)
        self.vector_retriever = self.index.as_retriever(similarity_top_k=self.fusion_top_k)
        self._bm25_retriever = self._build_bm25_retriever(storage_context)

    def _load_storage_context(self, index_dir: Path) -> StorageContext:
        """Load StorageContext, preferring FAISS when it is persisted."""

        try:
            from llama_index.vector_stores.faiss import FaissVectorStore  # type: ignore

            faiss_present = (
                (index_dir / "faiss.index").exists()
                or (index_dir / "faiss_store.index").exists()
                or _looks_like_faiss_index_file(index_dir / "default__vector_store.json")
            )

            if faiss_present:
                vs = FaissVectorStore.from_persist_dir(str(index_dir))
                return StorageContext.from_defaults(persist_dir=str(index_dir), vector_store=vs)
        except Exception as e:
            logger.warning(f"faiss_vector_store_unavailable_fallback err={e}")

        return StorageContext.from_defaults(persist_dir=str(index_dir))

    def _build_bm25_retriever(self, storage_context: StorageContext):
        """Load BM25 retriever from disk if available; otherwise build from docstore.

        Building BM25 can be expensive. For CLI one-shot runs, we rely on ingest-time
        persistence (index_dir/bm25) to keep ask fast.
        """

        try:
            from llama_index.retrievers.bm25 import BM25Retriever  # type: ignore

            bm25_dir = self.index_dir / "bm25"
            if (bm25_dir / "retriever.json").exists():
                return BM25Retriever.from_persist_dir(path=str(bm25_dir))

            nodes = list(storage_context.docstore.docs.values())
            if not nodes:
                return None

            # Fallback for old indices created before we persisted BM25.
            bm25 = BM25Retriever.from_defaults(nodes=nodes, similarity_top_k=self.fusion_top_k, verbose=False, skip_stemming=True)
            try:
                bm25_dir.mkdir(parents=True, exist_ok=True)
                bm25.persist(path=str(bm25_dir))
            except Exception as e:
                logger.warning(f"bm25_persist_failed_after_build err={e}")
            return bm25
        except Exception as e:
            logger.warning(f"bm25_retriever_unavailable_vector_only err={e}")
            return None

    def retrieve(self, query: str, top_k: int = 8, enable_bm25: bool = True) -> tuple[list[RetrievedEvidence], dict[str, Any]]:
        """Hybrid retrieval with deterministic fusion.

        Pipeline:
        - Vector retriever (semantic)
        - BM25 retriever (lexical) [optional]
        - Fusion: Reciprocal Rank Fusion (RRF)

        Note: we do not mix raw scores from different retrievers.
        """

        vector_hits: list[NodeWithScore] = self.vector_retriever.retrieve(query)
        bm25_hits: list[NodeWithScore] = []
        all_lists: list[list[NodeWithScore]] = [vector_hits]

        bm25_used = bool(enable_bm25 and self._bm25_retriever is not None)
        if bm25_used:
            try:
                bm25_hits = list(self._bm25_retriever.retrieve(query))
                all_lists.append(bm25_hits)
            except Exception as e:
                bm25_used = False
                logger.warning(f"bm25_retrieve_failed_vector_only err={e}")

        fused = _reciprocal_rank_fusion(all_lists, top_k=top_k)

        q_preview = (query or "").replace("\n", " ")[:60]
        logger.info(
            "retrieval_pipeline vector=%s bm25=%s fusion=rrf q=\"%s\" vector_hits=%d bm25_hits=%d fused=%d top_k=%d",
            True,
            bm25_used,
            q_preview,
            len(vector_hits),
            len(bm25_hits),
            len(fused),
            int(top_k or 0),
        )

        evidences = [
            RetrievedEvidence(
                node_id=h.node.node_id,
                score=float(h.score or 0.0),
                text=h.node.text,
                metadata=dict(h.node.metadata or {}),
            )
            for h in fused
        ]

        trace = {
            "vector_hits": len(vector_hits),
            "bm25_hits": len(bm25_hits),
            "fusion_method": "rrf",
        }
        return evidences, trace

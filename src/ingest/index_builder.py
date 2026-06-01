from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from llama_index.core import Settings, StorageContext, VectorStoreIndex
from llama_index.core.schema import TextNode
from llama_index.core.storage.docstore import SimpleDocumentStore
from llama_index.core.vector_stores import SimpleVectorStore

from src.adapters.llm.base import EmbeddingAdapter
from src.domain.entities import Chunk
from src.ingest.structured_chunker import StructuredChunk
from src.retrieval.node_conversion import structured_chunk_to_text_node
from src.infrastructure.vector_store.faiss_store import try_create_faiss_vector_store
from src.retrieval.openai_embed_model import OpenAICompatibleEmbeddingModel


logger = logging.getLogger(__name__)


def _rewrite_json_utf8_no_ascii(path: Path) -> None:
    """Rewrite a JSON file with ensure_ascii=False for human readability.

    This does NOT change semantics: JSON escape sequences like '\u4e2d\u6587'
    are equivalent to raw UTF-8 characters once parsed.
    """

    if not path.exists() or not path.is_file():
        return

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return

    try:
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        return


@dataclass
class IndexBuildResult:
    index_dir: Path
    used_faiss: bool


class IndexBuilder:
    def __init__(self, artifacts_dir: Path, embedding_adapter: EmbeddingAdapter, require_faiss: bool = True):
        self.artifacts_dir = artifacts_dir
        self.embedding_adapter = embedding_adapter
        self.require_faiss = bool(require_faiss)

    def build(
        self,
        document_id: str,
        version: str,
        chunks: list[Chunk] | None = None,
        structured_chunks: list[StructuredChunk] | None = None,
    ) -> IndexBuildResult:
        index_dir = self.artifacts_dir / "index" / document_id
        index_dir.mkdir(parents=True, exist_ok=True)

        # Embed via adapter (OpenAI-compatible) and provide to LlamaIndex
        embed_model = OpenAICompatibleEmbeddingModel(self.embedding_adapter)
        Settings.embed_model = embed_model

        nodes: list[TextNode] = []

        if structured_chunks is not None:
            for sc in structured_chunks:
                nodes.append(structured_chunk_to_text_node(chunk=sc, document_id=document_id, version=version))
        else:
            chunks = chunks or []
            for c in chunks:
                metadata = {
                    "document_id": document_id,
                    "version": version,
                    "page_start": c.page_start,
                    "page_end": c.page_end,
                    "clause_no": c.clause_no,
                    "section_path": c.section_path,
                    "block_type": c.block_type,
                    "chunk_id": c.chunk_id,
                }
                nodes.append(TextNode(text=c.text, metadata=metadata, id_=c.chunk_id))

        # Determine embedding dim from first chunk
        if not nodes:
            raise ValueError("no chunks to index")
        dim = len(embed_model.get_text_embedding(nodes[0].text))

        vector_store = try_create_faiss_vector_store(dim=dim, persist_dir=index_dir)
        used_faiss = vector_store is not None

        if vector_store is None:
            if self.require_faiss:
                raise RuntimeError(
                    "FAISS is required (retrieval.require_faiss=true) but faiss-cpu/llama-index-vector-stores-faiss is not installed. "
                    "Install with: pip install faiss-cpu llama-index-vector-stores-faiss"
                )
            logger.warning("faiss_unavailable_fallback_to_simple_vector_store")
            vector_store = SimpleVectorStore()

        storage_context = StorageContext.from_defaults(
            docstore=SimpleDocumentStore(),
            vector_store=vector_store,
        )

        index = VectorStoreIndex(nodes=nodes, storage_context=storage_context)
        storage_context.persist(persist_dir=str(index_dir))

        # Persist BM25 retriever alongside the vector index so ask can load it instantly.
        # This avoids rebuilding BM25 on every CLI invocation.
        try:
            from llama_index.retrievers.bm25 import BM25Retriever  # type: ignore

            bm25_dir = index_dir / "bm25"
            bm25_dir.mkdir(parents=True, exist_ok=True)
            bm25 = BM25Retriever.from_defaults(nodes=nodes, similarity_top_k=30, verbose=False, skip_stemming=True)
            bm25.persist(path=str(bm25_dir))
        except Exception as e:
            logger.warning(f"bm25_persist_failed_vector_only err={e}")

        # Improve artifact readability: keep Chinese characters as UTF-8 in JSON.
        # Do NOT touch vector store files (may be FAISS binary disguised as .json).
        _rewrite_json_utf8_no_ascii(index_dir / "docstore.json")
        _rewrite_json_utf8_no_ascii(index_dir / "index_store.json")
        _rewrite_json_utf8_no_ascii(index_dir / "graph_store.json")

        return IndexBuildResult(index_dir=index_dir, used_faiss=used_faiss)

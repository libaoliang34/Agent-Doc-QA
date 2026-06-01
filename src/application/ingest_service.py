from __future__ import annotations

import json
from pathlib import Path

import yaml

from src.adapters.llm.base import EmbeddingAdapter
from src.ingest.document_parser import DocumentParser
from src.ingest.mineru_v2_document_parser import MinerUDocumentParser
from src.ingest.structured_chunker import MinerUV2StructuredChunker, StructuredChunkingConfig
from src.ingest.parsers.base import MinerUOptions
from src.ingest.index_builder import IndexBuilder, IndexBuildResult
from src.infrastructure.artifact_store.local_store import LocalArtifactStore
from src.infrastructure.registry.sqlite_registry import DocumentRegistryItem, SqliteRegistry


class IngestService:
    def __init__(
        self,
        artifacts_dir: Path,
        embedding_adapter: EmbeddingAdapter,
        require_faiss: bool = True,
        parser_backend: str = "auto",
        mineru_options: MinerUOptions | None = None,
    ):
        self.artifacts_dir = artifacts_dir
        self.embedding_adapter = embedding_adapter
        self.require_faiss = bool(require_faiss)
        self.parser_backend = parser_backend
        self.mineru_options = mineru_options

    def ingest(self, pdf_path: str, doc_id: str, domain_profile_path: str, version: str = "v1", max_pages: int = 0) -> IndexBuildResult:
        store = LocalArtifactStore(self.artifacts_dir)
        store.ensure()

        profile = yaml.safe_load(Path(domain_profile_path).read_text(encoding="utf-8"))
        chunk_profile = profile.get("chunking", {}) or {}
        structured_max_chars = int(chunk_profile.get("structured_section_max_chars", 2500))

        parser = DocumentParser(
            artifacts_dir=self.artifacts_dir,
            backend=self.parser_backend,
            mineru_options=self.mineru_options,
        )
        parsed = parser.parse(pdf_path=pdf_path, document_id=doc_id, version=version, max_pages=max_pages)


        # MinerU v2: structure-aware chunking using content_list_v2.json as source of truth
        v2_path = (parsed.metadata or {}).get("mineru_content_list_v2")
        if str((parsed.metadata or {}).get("parser_backend") or "") != "mineru" or not v2_path:
            raise RuntimeError("Ingest chunking requires MinerU v2 content_list_v2.json (parser_backend=mineru)")

        def _node_to_dict(n):
            return {
                "title": n.title,
                "level": n.level,
                "page_start": n.page_start,
                "bbox": n.bbox,
                "is_explicit_title": getattr(n, "is_explicit_title", True),
                "children": [_node_to_dict(c) for c in n.children],
                "table_count": len(getattr(n, "tables", []) or []),
                "paragraph_count": len(getattr(n, "paragraphs", []) or []),
            }

        parser_v2 = MinerUDocumentParser()
        blocks_v2 = parser_v2.load_blocks(Path(v2_path))
        tree = parser_v2.build_tree(document_id=doc_id, blocks=blocks_v2)

        # Persist document tree for demo/debugging.
        tree_path = self.artifacts_dir / "ingest" / doc_id / "document_tree.json"
        tree_path.parent.mkdir(parents=True, exist_ok=True)
        tree_path.write_text(json.dumps(_node_to_dict(tree.root), ensure_ascii=False, indent=2), encoding="utf-8")

        structured_chunker = MinerUV2StructuredChunker(StructuredChunkingConfig(max_section_chars=structured_max_chars))
        structured_chunks, _chunks = structured_chunker.chunk(tree)

        # Persist structured chunks for inspection (MinerU v2 only)
        # Note: runtime retrieval does NOT read this file. It is only for debugging/demo.
        if structured_chunks is not None:
            s_path = self.artifacts_dir / "ingest" / doc_id / "structured_chunks.jsonl"
            with s_path.open("w", encoding="utf-8") as f:
                for sc in structured_chunks:
                    f.write(json.dumps(sc.__dict__, ensure_ascii=False) + "\n")

        builder = IndexBuilder(
            artifacts_dir=self.artifacts_dir,
            embedding_adapter=self.embedding_adapter,
            require_faiss=self.require_faiss,
        )
        res = builder.build(document_id=doc_id, version=version, structured_chunks=structured_chunks)

        # Persist doc metadata for QA runtime: domain is primarily decided at ingest time.
        domain = str(profile.get("name") or "standard")
        registry = SqliteRegistry(self.artifacts_dir / "registry.sqlite")
        registry.upsert(DocumentRegistryItem(
            doc_id=doc_id,
            version=version,
            index_dir=str(res.index_dir),
            domain=domain,
        ))

        return res

from __future__ import annotations

from pathlib import Path


def try_create_faiss_vector_store(dim: int, persist_dir: Path):
    """Best-effort FAISS vector store.

    If FAISS is not installed, returns None.
    """

    try:
        import faiss  # type: ignore
        from llama_index.vector_stores.faiss import FaissVectorStore  # type: ignore
    except Exception:
        return None

    index = faiss.IndexFlatIP(dim)
    vector_store = FaissVectorStore(faiss_index=index)

    # Persist is handled by StorageContext.persist()
    persist_dir.mkdir(parents=True, exist_ok=True)
    return vector_store

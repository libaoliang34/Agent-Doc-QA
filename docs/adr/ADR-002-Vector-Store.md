# ADR-002 — Vector Store (MVP)

## Decision
Use **FAISS** as the MVP vector store.

## Context
The take-home requires a runnable, reproducible system with minimal infra.

## Rationale
- Zero external dependency / deployment overhead
- Fast local indexing and retrieval
- Works well with LlamaIndex integration

## Consequences
- No built-in filtering/replication; production-grade stores (Qdrant/Milvus) are out of scope for MVP.

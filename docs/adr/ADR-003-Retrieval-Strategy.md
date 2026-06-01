# ADR-003 — Retrieval Strategy

## Decision
Use **Hybrid Retrieval** (Vector + BM25) for the MVP.

## Context
Standards/contract-like PDFs contain many numeric IDs and clause references where lexical matching matters.

## Rationale
- Vector retrieval improves semantic recall
- BM25 improves precise matching for clause numbers / keywords
- QueryFusion (LlamaIndex) offers a practical hybrid composition within MVP time

## Consequences
- Requires a lightweight tokenizer and candidate pool tuning (e.g., fusion_top_k).

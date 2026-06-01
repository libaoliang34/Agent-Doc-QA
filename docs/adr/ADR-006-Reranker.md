# ADR-006 — Ranking (RRF Only)

## Decision
Use **RRF (Reciprocal Rank Fusion)** as the **only** ranking step in the retrieval pipeline for the MVP.

## Context
We combine two retrieval signals:
- Vector retrieval for semantic recall
- BM25 retrieval for lexical / clause-number exact match

A separate reranker (heuristic or model-based) adds complexity and dependencies that are not justified for a 4–6 hour MVP.

## Rationale
- Keeps the system simple, deterministic, and easy to reproduce
- Avoids heavy dependencies and extra tuning surface
- Still captures the main benefit of hybrid retrieval via RRF fusion ordering

## Consequences
- Top-k precision may be lower than a strong model reranker in some cases
- If needed, a dedicated reranker can be added as Future Scope

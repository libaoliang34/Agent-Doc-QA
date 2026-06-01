# ADR-005 — Embedding Model

## Decision
Use an **OpenAI-compatible embedding provider** (configurable) for the MVP.

## Context
The assignment environment may use OpenAI-compatible endpoints or Azure OpenAI AAD.

## Rationale
- Provider abstraction enables switching without code changes
- Keeps the system runnable within 4–6 hours

## Consequences
- Must document the required env vars and provide a .env.example.

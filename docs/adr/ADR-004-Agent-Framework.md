# ADR-004 — Agent Framework

## Decision
Use **LangGraph** for the QA workflow orchestration.

## Context
The solution must show a clear Agent workflow with retries, refusal, and verification.

## Rationale
- Explicit state machine (easy to explain in interview)
- Node-level testability and debuggability
- Natural fit for Plan → Retrieve → Generate → Verify loop

## Consequences
- Keep the graph small and deterministic for MVP; avoid over-engineering.

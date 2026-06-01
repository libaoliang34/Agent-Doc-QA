# ADR-001 — OCR Strategy

## Decision
Use **MinerU** as the default OCR + table structure parsing stack for scanned PDFs in the MVP.

## Context
The input PDF is typically scanned (no reliable text layer) and contains Chinese clauses and tables.

## Rationale
- MinerU is designed for document understanding workloads (OCR + layout + tables)
- Produces structured outputs (e.g., `content_list.json` with `type=table` and `table_body` HTML) suitable for RAG ingestion
- Local/offline friendly and aligns with take-home constraints

## Consequences
- MinerU depends on `onnxruntime`; Windows environments may require pinning a compatible `onnxruntime` version and installing VC++ runtime.
- Pipeline must still handle OCR noise and layout issues via chunking + verification.

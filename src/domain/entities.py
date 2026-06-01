from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


BlockType = Literal["TEXT", "TABLE", "FORMULA"]


@dataclass
class DocumentBlock:
    block_id: str
    page: int
    block_type: BlockType
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Chunk:
    chunk_id: str
    page_start: int
    page_end: int
    block_type: BlockType
    text: str
    clause_no: str
    section_path: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Citation:
    document_id: str
    version: str
    page: int
    clause: str
    chunk_id: str
    snippet: str
    # End page for multi-page chunks (optional; page field remains page_start for backward compatibility)
    page_end: int | None = None


@dataclass
class VerificationResult:
    status: Literal["PASS", "RETRY", "REJECT"]
    has_evidence: bool
    hallucination_risk: Literal["LOW", "MEDIUM", "HIGH"]
    should_refuse: bool
    reasons: list[str] = field(default_factory=list)


@dataclass
class AnswerDTO:
    trace_id: str
    question_id: str
    answer: str
    citations: list[Citation]
    verification: VerificationResult
    debug: dict[str, Any] = field(default_factory=dict)

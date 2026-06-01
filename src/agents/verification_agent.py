from __future__ import annotations

import re
from dataclasses import dataclass

from src.domain.entities import Citation, VerificationResult


# Default numeric/unit pattern used when domain profile does not provide overrides.
_DEFAULT_NUM_UNIT_PATTERNS = [r"\d+(\.\d+)?\s*(MPa|HB|HRC|mm|%|AQL|N)"]
_QUOTED_TERM_RE = re.compile(r"[\"“‘](.+?)[\"”’]")


@dataclass
class VerificationConfig:
    min_citations: int = 1
    numeric_unit_required: bool = True
    # Regex patterns for numeric/unit tokens. If None, use defaults.
    numeric_unit_patterns: list[str] | None = None


class VerificationPipeline:
    def __init__(self, cfg: VerificationConfig):
        self.cfg = cfg
        patterns = cfg.numeric_unit_patterns or _DEFAULT_NUM_UNIT_PATTERNS
        # Compile once for performance and consistent behavior.
        self._num_unit_res = [re.compile(p) for p in patterns if p]

    def verify(self, question: str, answer: str, citations: list[Citation]) -> VerificationResult:
        reasons: list[str] = []

        has_evidence = len(citations) >= self.cfg.min_citations
        if not has_evidence:
            reasons.append("no_citations")

        joined_snippets = "\n".join([c.snippet for c in citations])

        # If the question contains quoted key terms (e.g. "苹果绿色"), require them to appear in evidence.
        # This improves no-answer handling for standard docs.
        quoted_terms = [t.strip() for t in _QUOTED_TERM_RE.findall(question or "") if t.strip()]
        for term in quoted_terms:
            if term and term not in joined_snippets:
                reasons.append(f"quoted_term_not_in_evidence:{term}")
                return VerificationResult(
                    status="REJECT",
                    has_evidence=has_evidence,
                    hallucination_risk="HIGH",
                    should_refuse=True,
                    reasons=reasons,
                )

        # Numeric/unit consistency (MVP regex-based, profile-configurable)
        hallucination_risk = "LOW"
        if self.cfg.numeric_unit_required and self._num_unit_res:
            answer_has_num_unit = any(r.search(answer or "") for r in self._num_unit_res)
            if answer_has_num_unit:
                # Need at least one snippet containing a number/unit token
                if not any(r.search(joined_snippets) for r in self._num_unit_res):
                    reasons.append("numeric_unit_not_supported_by_citation")
                    hallucination_risk = "HIGH"

        if not has_evidence:
            return VerificationResult(
                status="RETRY",
                has_evidence=False,
                hallucination_risk="HIGH",
                should_refuse=False,
                reasons=reasons,
            )

        if hallucination_risk == "HIGH":
            # Retry first; caller can escalate to reject
            return VerificationResult(
                status="RETRY",
                has_evidence=True,
                hallucination_risk="HIGH",
                should_refuse=False,
                reasons=reasons,
            )

        return VerificationResult(
            status="PASS",
            has_evidence=True,
            hallucination_risk="LOW",
            should_refuse=False,
            reasons=reasons,
        )

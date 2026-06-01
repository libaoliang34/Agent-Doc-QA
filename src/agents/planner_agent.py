from __future__ import annotations

import re
from dataclasses import dataclass

from src.adapters.llm.base import ChatMessage, LLMAdapter


@dataclass
class PlanResult:
    sub_questions: list[str]


def _heuristic_split(question: str) -> list[str]:
    parts = re.split(r"同时|并且|以及|,|，|;|；", question)
    parts = [p.strip() for p in parts if p.strip()]
    return parts if parts else [question]


def plan_question(llm: LLMAdapter, question: str) -> PlanResult:
    # MVP: heuristic first; LLM can be added later as a refinement.
    subs = _heuristic_split(question)
    return PlanResult(sub_questions=subs)

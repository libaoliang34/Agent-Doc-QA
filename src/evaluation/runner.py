from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.application.qa_service import QAService


def _check_citation_quality(ans: Any, tags: list[str]) -> list[str]:
    fails: list[str] = []
    citations = list(getattr(ans, "citations", []) or [])
    v = getattr(ans, "verification", None)

    if not citations:
        fails.append("no_citations")
        return fails

    # Basic: page should be > 0 for at least one citation.
    if not any(getattr(c, "page", 0) and int(getattr(c, "page", 0)) > 0 for c in citations):
        fails.append("citation_page_not_positive")

    # Tag-driven checks
    if "clause" in tags:
        # Expect at least one non-UNKNOWN, non-TABLE clause for clause questions.
        ok_clause = any(str(getattr(c, "clause", "")) not in ("UNKNOWN", "TABLE") for c in citations)
        if not ok_clause:
            fails.append("clause_tag_missing_structured_clause")

    if "table" in tags:
        # Table chunks are labeled as clause == "TABLE" by our structured chunking.
        ok_table = any(str(getattr(c, "clause", "")) == "TABLE" for c in citations)
        if not ok_table:
            fails.append("table_tag_missing_table_citation")

    if "numeric" in tags:
        # For numeric questions, ensure verification didn't flag numeric/unit hallucination.
        reasons = list(getattr(v, "reasons", []) or []) if v is not None else []
        if "numeric_unit_not_supported_by_citation" in reasons:
            fails.append("numeric_tag_failed_unit_support")

    return fails


def run_eval(qa: QAService, doc_id: str, dataset_path: Path) -> dict[str, Any]:
    items = [json.loads(l) for l in dataset_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    results = []
    ok = 0
    for it in items:
        q = it["question"]
        expect_refuse = bool(it.get("expect_refuse"))
        tags = list(it.get("tags") or [])

        ans = qa.ask(doc_id=doc_id, question=q, debug=False)

        got_refuse = bool(ans.verification.should_refuse)
        pass_refuse = got_refuse == expect_refuse
        has_citation = len(ans.citations) > 0

        extra_fails: list[str] = []
        if not expect_refuse:
            extra_fails = _check_citation_quality(ans, tags=tags)

        eval_pass = False
        if expect_refuse:
            eval_pass = pass_refuse
        else:
            eval_pass = pass_refuse and has_citation and not extra_fails

        item_res = {
            "id": it.get("id"),
            "question": q,
            "tags": tags,
            "expect_refuse": expect_refuse,
            "got_refuse": got_refuse,
            "status": "PASS" if eval_pass else "FAIL",
            "has_citation": has_citation,
            "verification_risk": ans.verification.hallucination_risk,
            "verification_reasons": ans.verification.reasons,
            "failed_checks": extra_fails,
        }
        results.append(item_res)
        if eval_pass:
            ok += 1

    return {
        "dataset": str(dataset_path),
        "total": len(items),
        "passed": ok,
        "results": results,
    }

from __future__ import annotations

from dataclasses import dataclass
import re

from src.adapters.llm.base import ChatMessage, LLMAdapter
from src.domain.entities import Citation
from src.retrieval.llamaindex_layer import RetrievedEvidence


@dataclass
class AnswerDraft:
    answer: str
    citations: list[Citation]


def _normalize_snippet_text(text: str) -> str:
    # Normalize whitespace while keeping table separators readable.
    return re.sub(r"\s+", " ", text).strip()


def _extract_query_terms(question: str) -> list[str]:
    # Minimal heuristic term extraction without extra dependencies.
    # - alphanum tokens: AQL, 0.065, M10
    # - Chinese phrases: 连续中文 >= 2 chars
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9_\-\.\/]{1,}|[\u4e00-\u9fff]{2,}", question)
    uniq: list[str] = []
    for t in tokens:
        if t not in uniq:
            uniq.append(t)
    # Prefer longer terms first
    return sorted(uniq, key=len, reverse=True)[:8]


def _make_snippet(text: str, question: str, max_len: int = 220) -> str:
    norm = _normalize_snippet_text(text)
    if not norm:
        return ""

    terms = _extract_query_terms(question)
    hit_idx = None
    for t in terms:
        if re.match(r"^[A-Za-z0-9]", t):
            m = re.search(re.escape(t), norm, flags=re.IGNORECASE)
            if m:
                hit_idx = m.start()
                break
        else:
            idx = norm.find(t)
            if idx >= 0:
                hit_idx = idx
                break

    if hit_idx is None:
        snippet = norm[:max_len]
        return snippet + ("…" if len(norm) > len(snippet) else "")

    # Window around the first hit
    start = max(0, hit_idx - max_len // 3)
    end = min(len(norm), start + max_len)
    snippet = norm[start:end]
    if start > 0:
        snippet = "…" + snippet
    if end < len(norm):
        snippet = snippet + "…"
    return snippet


def _make_citations(doc_id: str, version: str, question: str, evidences: list[RetrievedEvidence]) -> list[Citation]:
    out: list[Citation] = []
    for ev in evidences:
        page_start = int(ev.metadata.get("page_start") or ev.metadata.get("page") or 0)
        page_end_val = ev.metadata.get("page_end")
        page_end = int(page_end_val) if page_end_val is not None else None
        clause = str(ev.metadata.get("clause_no") or "UNKNOWN")
        if clause == "UNKNOWN":
            section_path = str(ev.metadata.get("section_path") or "")
            m = re.findall(r"(\d+(?:\.\d+)*)", section_path)
            if m:
                clause = m[-1]
        snippet = _make_snippet(ev.text, question=question, max_len=220)
        out.append(Citation(
            document_id=doc_id,
            version=version,
            page=page_start,
            page_end=page_end,
            clause=clause,
            chunk_id=str(ev.metadata.get("chunk_id") or ev.node_id),
            snippet=snippet,
        ))
    return out


def generate_answer(llm: LLMAdapter, doc_id: str, version: str, question: str, evidences: list[RetrievedEvidence]) -> AnswerDraft:
    citations = _make_citations(doc_id, version, question, evidences)

    def _page_label(c: Citation) -> str:
        if c.page_end and c.page_end != c.page:
            return f"p{c.page}-{c.page_end}"
        return f"p{c.page}"

    def _section_label(ev: RetrievedEvidence) -> str:
        sp = str(ev.metadata.get("section_path") or "")
        if not sp:
            return ""
        # Keep it short for prompt readability
        return sp[:80]

    evidence_block = "\n\n".join(
        [
            f"[E{i+1}] ({_page_label(c)}, clause {c.clause}{(' | ' + _section_label(evidences[i])) if _section_label(evidences[i]) else ''}) {evidences[i].text[:800]}"
            for i, c in enumerate(citations)
        ]
    )

    prompt = (
        "你是一个严谨的标准文档问答助手。只允许基于给定证据回答。\n"
        "- 若证据不足以支持答案，请明确说‘无法从文档中找到依据’，并建议用户提供更具体条款/关键词。\n"
        "- 回答需要结构化：先给结论，再给依据摘要。\n"
        "- 不要编造页码或条款号。\n\n"
        f"问题：{question}\n\n"
        f"证据：\n{evidence_block}\n"
    )

    text = llm.chat([ChatMessage(role="user", content=prompt)], temperature=0.2)
    return AnswerDraft(answer=text, citations=citations)

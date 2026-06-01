from src.agents.verification_agent import VerificationConfig, VerificationPipeline
from src.domain.entities import Citation


def test_verification_retries_without_citations():
    vp = VerificationPipeline(VerificationConfig(min_citations=1, numeric_unit_required=False))
    res = vp.verify(question="q", answer="test", citations=[])
    assert res.status == "RETRY"


def test_verification_flags_numeric_without_support():
    vp = VerificationPipeline(VerificationConfig(min_citations=1, numeric_unit_required=True))
    citations = [Citation(document_id="d", version="v1", page=1, clause="1", chunk_id="c", snippet="无数值", page_end=None)]
    res = vp.verify(question="q", answer="抗拉强度为 100 MPa", citations=citations)
    assert res.status in ("RETRY", "REJECT")


def test_verification_uses_custom_numeric_unit_patterns():
    # Only treat "kg" as numeric/unit token in this test.
    vp = VerificationPipeline(VerificationConfig(
        min_citations=1,
        numeric_unit_required=True,
        numeric_unit_patterns=[r"\d+(\.\d+)?\s*kg"],
    ))
    citations = [Citation(document_id="d", version="v1", page=1, clause="1", chunk_id="c", snippet="证据里没有重量单位", page_end=None)]

    # Answer contains kg -> should be flagged because evidence doesn't.
    res1 = vp.verify(question="q", answer="重量为 2 kg", citations=citations)
    assert res1.status in ("RETRY", "REJECT")

    # Answer contains MPa -> should NOT be flagged because our custom pattern doesn't match.
    res2 = vp.verify(question="q", answer="抗拉强度为 100 MPa", citations=citations)
    assert res2.status == "PASS"


def test_verification_rejects_quoted_term_not_in_evidence():
    vp = VerificationPipeline(VerificationConfig(min_citations=1, numeric_unit_required=False))
    citations = [Citation(document_id="d", version="v1", page=1, clause="1", chunk_id="c", snippet="这里只是普通文本", page_end=None)]

    res1 = vp.verify(question="是否规定了“苹果绿色”？", answer="没有", citations=citations)
    assert res1.status == "REJECT"
    assert res1.should_refuse is True

    res2 = vp.verify(question="是否规定了‘键的颜色必须为蓝色’？", answer="没有", citations=citations)
    assert res2.status == "REJECT"
    assert res2.should_refuse is True

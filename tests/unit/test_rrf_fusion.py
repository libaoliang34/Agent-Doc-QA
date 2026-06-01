from __future__ import annotations

from llama_index.core.schema import NodeWithScore, TextNode

from src.retrieval.llamaindex_layer import _reciprocal_rank_fusion


def test_rrf_fusion_prefers_items_appearing_in_multiple_lists():
    a = TextNode(text="A", id_="a")
    b = TextNode(text="B", id_="b")
    c = TextNode(text="C", id_="c")

    # a appears in both lists (even with mediocre ranks), should win
    l1 = [NodeWithScore(node=b, score=0.9), NodeWithScore(node=a, score=0.8)]
    l2 = [NodeWithScore(node=c, score=10.0), NodeWithScore(node=a, score=9.0)]

    fused = _reciprocal_rank_fusion([l1, l2], top_k=3, rrf_k=1)
    assert fused[0].node.node_id == "a"

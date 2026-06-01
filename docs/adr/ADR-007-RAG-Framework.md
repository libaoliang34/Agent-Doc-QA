# ADR-007 — RAG Framework：LlamaIndex

## Context

当前设计在 RAG 相关能力上包含较多自定义实现（如 IndexBuilder、RetrievalStrategy、Vector/BM25/Hybrid Retrieval、Citation、Evaluation 等）。

在本次笔试的时间限制（4–6 小时）下，过多的自研框架会带来：
- 交付风险上升（功能无法闭环/难以复现）
- 测试与验证成本上升
- 与社区成熟方案重复造轮子

## Decision

MVP 使用 **LlamaIndex** 作为 RAG Framework。

## Reason

- 缩短开发时间
- 避免重复造轮子
- 内置 Citation 支持
- 内置 Retriever 抽象
- 内置 Evaluation 能力
- 更符合笔试时间限制

## Alternatives

1. **完全自研 RAG 框架**：可控但实现成本高，验证与调优周期长。
2. **LangChain**：生态完善，但在本项目中需要额外拼装 Citation/Eval/检索抽象，且与现有“LangGraph 状态机”组合会增加心智负担。

## Consequences

- 检索与索引能力以 LlamaIndex 为基础实现；自定义代码聚焦在“业务价值更高”的 Agent 能力：
  - DocumentParser
  - ClauseChunker
  - PlannerAgent
  - VerificationPipeline
  - Domain Profile
  - LangGraph Workflow
- Hybrid Retrieval 思想保留，但实现方式切换为 LlamaIndex 的组合式 Retriever（如 QueryFusionRetriever + reranker + CitationQueryEngine）。
- 未来如需替换向量库或检索策略，可优先沿用 LlamaIndex 的扩展点，减少迁移成本。

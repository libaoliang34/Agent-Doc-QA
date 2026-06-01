# AI Usage Documentation

本项目允许并鼓励使用 AI 工具辅助开发。这里记录：使用了哪些工具、AI 参与了哪些环节、如何校验与修正 AI 输出。

## 1. 使用工具清单

- GitHub Copilot CLI：代码骨架搭建、模块拆分、重复代码生成、重构与清理无用代码
- 大模型对话工具（如 ChatGPT/Claude）：设计文档收敛、ADR 起草、边界条件梳理

## 2. AI 参与的关键环节

1) **架构收敛**
- 将检索/索引能力收敛到 LlamaIndex（见 ADR-007）
- 保留自定义能力：MinerU v2 结构化 DocumentParser、StructuredChunk、PlannerAgent、VerificationPipeline、Domain Profile、LangGraph Workflow

2) **实现加速**
- 生成 CLI/API 骨架（Typer + FastAPI）
- 生成结构化 ingest 与检索层代码骨架：FAISS + BM25 → RRF 融合排序

3) **测试与校验**
- 通过 `interfaces.cli.main ingest/ask/eval` 跑通端到端闭环
- 使用 golden dataset 覆盖：表格问题、无答案问题
- 用 VerificationPipeline 对 citations 覆盖率与关键数值/单位一致性做基本自检

## 3. AI 输出的校验与修正

- 不直接信任答案：必须提供 citations，并由 VerificationPipeline 判定 PASS/RETRY/REJECT
- 不直接信任代码：必须通过测试与可复现命令验证后再合并

## 4. 不提交敏感信息

- 不提交 API Key：使用 `.env.example` 给出配置模板
- 运行时由环境变量注入

# DESIGN FINAL V3：Agent Doc QA — 智能文档问答 Agent 原型

> **版本**：FINAL_V3（在 FINAL 基础上做架构收敛：RAG 采用 LlamaIndex）
>
> **定位**：可运行、可评估、可演进的"扫描 PDF 文档问答 Agent"完整设计文档。
>
> **三条红线**：
> 1. 笔试 4–6 小时 MVP **必须可运行**（Quick Start 一键启动）
> 2. 每个架构决策**必须可解释**（ADR + 取舍说明）
> 3. 每条答案**必须可验证**（Golden Dataset + Eval 脚本）

---

## 目录

- [0. 快速结论](#0-快速结论)
- [1. Architecture Principles](#1-architecture-principles)
- [2. Architecture Decision Records（ADR）](#2-architecture-decision-records)
- [3. Domain Model（DDD）](#3-domain-model)
- [4. Project Structure](#4-project-structure)
- [5. 核心组件：DocumentParser](#5-核心组件documentparser)
- [6. Ingest Pipeline](#6-ingest-pipeline)
- [7. Agent Architecture & QA Workflow](#7-agent-architecture--qa-workflow)
- [8. Retrieval Abstraction](#8-retrieval-abstraction)
- [9. Verification Pipeline](#9-verification-pipeline)
- [10. LLM Adapter（多模型适配）](#10-llm-adapter多模型适配)
- [11. Domain Profile System（多领域适配）](#11-domain-profile-system多领域适配)
- [12. Security & Authorization](#12-security--authorization)
- [13. Observability & Audit](#13-observability--audit)
- [14. Configuration Governance](#14-configuration-governance)
- [15. Evaluation Framework](#15-evaluation-framework)
- [16. Deployment（部署与启动）](#16-deployment部署与启动)
- [17. AI Usage Documentation](#17-ai-usage-documentation)
- [18. Demo Materials Guide](#18-demo-materials-guide)
- [19. 业务场景迁移方案](#19-业务场景迁移方案)
- [20. MVP vs Future Scope](#20-mvp-vs-future-scope)
- [21. MVP Boundary](#21-mvp-boundary)

---

## 0. 快速结论

**系统做什么：**

```
PDF
  ↓
DocumentParser（扫描检测 → 选择解析后端；MVP ingest 依赖 MinerU v2 content_list_v2.json）
  ↓
MinerUDocumentParser + MinerUV2StructuredChunker（DocumentTree → StructuredChunk）
  ↓
IndexBuilder（StructuredChunk → TextNode → VectorStoreIndex(FAISS) + BM25(persist)）
  ↓
QA Workflow（Plan → Retrieve(Vector+BM25+RRF) → Generate → Verify）
  ↓
输出：Answer + Citations（可追溯证据链）+ Verification 结果
```

**核心输出结构：**

```json
{
  "trace_id": "uuid",
  "question_id": "q1",
  "answer": "键的抗拉强度要求为 ...",
  "citations": [
    {
      "document_id": "gbt-1568-2008",
      "version": "v1",
      "page": 3,
      "clause": "3.1",
      "chunk_id": "chunk-003-01",
      "snippet": "抗拉强度不低于 600 MPa"
    }
  ],
  "verification": {
    "status": "PASS",
    "has_evidence": true,
    "hallucination_risk": "LOW",
    "should_refuse": false,
    "reasons": []
  }
}
```

---

## 1. Architecture Principles

以下原则贯穿全部实现，不得违反：

| 原则 | 含义 | 体现 |
|------|------|------|
| **Parse First, Structure First** | 先结构化解析，再 chunk/检索 | DocumentParser → DocumentTree → StructuredChunk |
| **Evidence First** | 先检索证据，再生成；生成只消费 top-k 证据 | Retrieve → Generate |
| **Citation Required** | 输出必须包含 citations；无 citations 触发 RETRY/REJECT | VerificationPipeline（min_citations） |
| **Security by Default（Future）** | 本次 MVP 不实现鉴权，仅保留 metadata schema 与抽象边界 | Security Metadata Schema（12 章） |
| **Framework First, Custom Where Needed** | 优先使用成熟框架，必要处自定义 | RAG 采用 LlamaIndex；自定义聚焦 MinerU v2 结构化 ingest / Planner / Verification / LangGraph |
| **Adapter over Direct Dependency** | 通过接口隔离 LLM/Embedding，便于替换与测试 | LLMAdapter / EmbeddingAdapter |
| **Configuration over Hardcode** | 关键参数由配置驱动 | `config\default.yaml` + `config\domain_profiles\standard.yaml` |
| **Observable by Design** | 结构化日志 + trace_id / question_id | `src\observability\logger.py` + `tracer.py` |

---

## 2. Architecture Decision Records

> 见 `docs/adr/`，每个文件包含：Context / Decision / Alternatives / Consequences。

| ADR | 决策 | 关键取舍 |
|-----|------|---------|
| ADR-001 | 解析策略：MinerU（扫描件）+ Text Layer（非扫描件） | DocumentParser 先做扫描检测；MinerU 产出 `*_content_list_v2.json` 作为结构化 ingest 真源（本题 ingest 阶段要求 MinerU v2） |
| ADR-002 | 向量库：FAISS（MVP） | 零部署成本，本地可复现；替代：Qdrant（生产推荐，支持 metadata filter） |
| ADR-003 | 检索策略：Hybrid（BM25 + Vector） | 向量召回覆盖语义，BM25 覆盖条款号精确命中；替代：纯向量（丢失精确匹配） |
| ADR-004 | Agent 框架：LangGraph | 状态机可视化，节点可独立测试，回放方便；替代：自写状态机（更轻量但难维护） |
| ADR-005 | Embedding：OpenAI-compatible（支持 Azure OpenAI AAD） | 通过 Adapter 可切换 OpenAI-compatible/Azure AAD；更符合笔试可复现与环境限制（不要求本地大模型） |
| ADR-006 | Ranking：RRF Only（MVP） | 仅使用 RRF 融合排序（BM25 + Vector）作为最终排序，不引入额外 reranker，降低复杂度与依赖 |
| ADR-007 | RAG Framework：LlamaIndex（MVP） | 缩短开发时间，避免重复造轮子；内置 Retriever/Citation/Evaluation 能力，更符合笔试时间限制 |

---

## 3. Domain Model（以当前代码为准）

### 3.1 核心实体（`src\\domain\\entities.py`）

- **DocumentBlock**：Text layer 后端解析出的按页文本块（当前 ingest 主流程不使用，仅保留后端实现）
- **Chunk**：可检索单元（当前 ingest 使用 MinerU v2 结构化 chunk）
- **Citation**：答案引用（来源页码/条款号/chunk_id/snippet）
- **VerificationResult**：自检结果（PASS/RETRY/REJECT）
- **AnswerDTO**：对外输出（CLI/API）

**DocumentBlock**

| 字段 | 类型 | 说明 |
|------|------|------|
| block_id | str | |
| page | int | 1-based |
| block_type | TEXT/TABLE/FORMULA | |
| text | str | |
| metadata | dict | |

**Chunk**

| 字段 | 类型 | 说明 |
|------|------|------|
| chunk_id | str | |
| page_start | int | |
| page_end | int | |
| block_type | TEXT/TABLE/FORMULA | |
| text | str | |
| clause_no | str | `4.2` / `5.1` / `TABLE` / `UNKNOWN` |
| section_path | str | 章节路径（`" / "` 拼接） |
| metadata | dict | 结构化元信息（source/page/bbox 等） |

**Citation**

| 字段 | 类型 | 说明 |
|------|------|------|
| document_id | str | |
| version | str | 默认 `v1` |
| page | int | |
| page_end | int? | 可选 |
| clause | str | |
| chunk_id | str | |
| snippet | str | |

**VerificationResult**

| 字段 | 类型 | 说明 |
|------|------|------|
| status | PASS/RETRY/REJECT | |
| has_evidence | bool | |
| hallucination_risk | LOW/HIGH | |
| should_refuse | bool | |
| reasons | list[str] | |

---

## 4. Project Structure

> 原则：**扁平优于嵌套**，有实际代码的目录才创建；`tools/mcp/` 等 Future 目录不在 MVP 中建立。

```
agent-doc-qa/
├── src/
│   ├── adapters/llm/              # LLM/Embedding 适配（openai_compatible / azure_openai_aad）
│   ├── agents/                    # Agent 节点实现
│   │   ├── domain_router_agent.py
│   │   ├── planner_agent.py
│   │   ├── retrieval_agent.py
│   │   ├── answer_agent.py
│   │   └── verification_agent.py
│   ├── application/               # 用例编排
│   │   ├── ingest_service.py
│   │   └── qa_service.py
│   ├── domain/
│   │   └── entities.py            # DocumentBlock/Chunk/Citation/AnswerDTO/VerificationResult
│   ├── evaluation/
│   │   └── runner.py              # eval 运行器
│   ├── infrastructure/
│   │   ├── artifact_store/
│   │   │   └── local_store.py
│   │   ├── registry/
│   │   │   └── sqlite_registry.py # 存储 doc_id/version/index_dir/domain
│   │   └── vector_store/
│   │       └── faiss_store.py
│   ├── ingest/
│   │   ├── document_parser.py     # 扫描检测 + 选择 MinerU/text_layer 后端
│   │   ├── mineru_v2_document_parser.py
│   │   ├── structured_chunker.py
│   │   ├── index_builder.py       # StructuredChunk → LlamaIndex（FAISS）+ BM25(persist)
│   │   └── parsers/
│   │       ├── mineru_backend.py
│   │       └── text_layer_backend.py
│   ├── observability/
│   │   ├── logger.py              # JSON 日志
│   │   └── tracer.py              # trace_id / question_id 生成
│   ├── retrieval/
│   │   ├── llamaindex_layer.py    # Vector + BM25 + RRF
│   │   ├── node_conversion.py     # StructuredChunk → TextNode
│   │   └── openai_embed_model.py  # LlamaIndex embed model wrapper
│   ├── shared/
│   │   ├── config.py              # 读取 config/default.yaml + ${ENV_VAR} 插值 + .env
│   │   └── exceptions.py
│   └── workflows/
│       └── qa_graph.py            # LangGraph 状态机
│
├── interfaces/
│   ├── api/
│   │   ├── main.py
│   │   └── routes/
│   │       ├── ingest.py
│   │       └── qa.py
│   └── cli/
│       └── main.py                # Typer CLI（ingest/ask/eval）
│
├── config/
│   ├── default.yaml
│   └── domain_profiles/
│       └── standard.yaml
│
├── evaluation/
│   └── golden_dataset.jsonl
│
├── tests/
│   ├── unit/
│   └── integration/
│
├── docs/
│   ├── DESIGN_FINAL.md
│   ├── ai_usage.md
│   └── adr/
│       ├── ADR-001-OCR-Strategy.md
│       ├── ADR-002-Vector-Store.md
│       ├── ADR-003-Retrieval-Strategy.md
│       ├── ADR-004-Agent-Framework.md
│       ├── ADR-005-Embedding.md
│       ├── ADR-006-Reranker.md
│       └── ADR-007-RAG-Framework.md
│
├── .env.example
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

---

## 5. 核心组件：DocumentParser（以当前代码为准）

实现位置：`src\\ingest\\document_parser.py`

### 5.1 职责

- 对输入 PDF 做**扫描检测**（是否存在可用文本层）
- 按策略选择解析后端：`mineru` 或 `text_layer`
- 产出 `scan_report` 与 `backend` 信息，供 ingest 阶段决策/落盘

### 5.2 当前实现要点

- 扫描检测基于 PyMuPDF：统计每页 text coverage 与图片占比，输出 `ScanReport`
- 后端：
  - `mineru`：外部 MinerU 产出 `*_content_list_v2.json`（本项目 ingest 的真源）
  - `text_layer`：从 PDF text layer 提取按页文本块（当前 ingest 主流程不使用，仅保留后端实现）

---

## 6. Ingest Pipeline（以当前代码为准）

实现位置：`src\\application\\ingest_service.py`

### 6.1 MVP 支持范围

- ingest 阶段**要求 MinerU v2**（必须存在 `*_content_list_v2.json`）
- 不在 ingest 阶段实现自研 OCR / 表格抽取（由 MinerU 输出承接）

### 6.2 流程

1. `DocumentParser.parse()`：生成 `parse_report.json`，并得到 MinerU artifacts 路径
2. `MinerUDocumentParser.parse_content_list_v2()`：读取 `*_content_list_v2.json`，构建 `DocumentTree`
3. 落盘调试产物：
   - `artifacts\\ingest\\<doc_id>\\document_tree.json`
   - `artifacts\\ingest\\<doc_id>\\structured_chunks.jsonl`
4. `MinerUV2StructuredChunker.chunk()`：生成 `StructuredChunk` 列表（TEXT/TABLE）
5. `IndexBuilder.build_structured()`：
   - `StructuredChunk → TextNode`（见 `src\\retrieval\\node_conversion.py`）
   - 构建并持久化：
     - Vector：LlamaIndex + FAISS（`artifacts\\index\\<doc_id>\\`）
     - BM25：LlamaIndex BM25 retriever persist（`artifacts\\index\\<doc_id>\\bm25\\`）
6. `SqliteDocumentRegistry.upsert_document()`：记录 `doc_id/version/index_dir/domain`

---

## 7. Agent Architecture & QA Workflow

### 7.1 为什么是 Agent，而非普通 RAG

传统 RAG：`Retrieve → Generate`（一次性、无重试、无自检）

本系统具备：
- **Planner**：拆解复合问题、表格问题
- **VerificationPipeline**：自检 + 拒答
- **重试闭环**：验证失败 → 重试检索/生成/验证（最多 `max_retries` 次）
- **可观测状态机**：每个节点独立可测、可回放

### 7.2 Agent 职责边界

| Agent | 职责 | 不负责 |
|-------|------|--------|
| **DomainRouterAgent** | 选择 domain profile（MVP 默认 standard） | 权限校验 |
| **PlannerAgent** | 拆解多条款问题、识别表格问题；输出检索计划 | 实际检索 |
| **RetrievalAgent** | 调用 **LlamaIndex Retrieval Layer**（Vector + BM25 + RRF）召回证据；输出 top-k evidences | 权限过滤、答案生成 |
| **AnswerAgent** | 基于 top-k 证据生成答案；强制输出 citations | 验证答案 |
| **VerificationAgent** | 调用 VerificationPipeline；根据结果决定 PASS/RETRY/REJECT | 验证规则实现细节 |

> **注意**：本次笔试 MVP **不实现权限系统**（RBAC/ABAC/OIDC/JWT/SSO 等均不落地）。当前仅保留 Security Metadata Schema 与 Security Abstraction，作为未来扩展点（见 12 与 Future Scope）。

### 7.3 QA Graph（LangGraph 状态机）

实现：`src\\workflows\\qa_graph.py`

**QuestionState（运行期 dict）核心字段：**

- `trace_id` / `question_id` / `question`
- `domain`（优先从 registry 读取；当前 DomainRouter 恒返回 `standard`）
- `sub_questions`（Planner 输出）
- `evidences`（`RetrievedEvidence` 列表）
- `answer` / `citations` / `verification`
- `retry_count` / `debug`

**节点与转移：**

RouteDomain → Plan → Retrieve → Generate → Verify →（PASS/RETRY/REJECT）

**重试策略：**

- 重试次数由 `config.default.yaml` 中 `verification.max_retries` 控制
- 当 Verification 返回 `RETRY` 时，循环执行 Retrieve → Generate → Verify
- MVP 不做“参数阶梯化升级”（以可复现与可维护为优先）

### 7.4 State Machine 状态图

```
INIT
  → DOMAIN_ROUTED
  → PLANNED
  → RETRIEVED
  → GENERATED
  → VERIFIED
    ├── PASS → COMPLETED
    ├── RETRY → RETRIEVED（retry_count + 1）
    └── REJECT → REFUSED
```

### 7.5 LangGraph State Diagram

```mermaid
stateDiagram-V3

[*] --> RouteDomain

RouteDomain --> Plan

Plan --> Retrieve

Retrieve --> Generate

Generate --> Verify

Verify --> Complete : PASS

Verify --> Retrieve : RETRY

Verify --> Refuse : REJECT

Complete --> [*]

Refuse --> [*]
```

### 7.6 State Transition Example

示例问题：

> “表1中的AQL是多少，同时包装要求有哪些？”

Planner 输出（示例）：

- **SubQuestion 1**：查询表1（AQL 相关条目）
- **SubQuestion 2**：查询 5.1 条（包装要求）

完整流转（强调这是 Agent 能力体现，而不是一次性 RAG）：

1. **Route**：DomainRouterAgent 选择 `standard` profile
2. **Plan**：PlannerAgent 拆解为表格子问题 + 条款子问题
3. **Retrieve**：基于 LlamaIndex Hybrid Retrieval（BM25 + Vector）分别召回 table chunk 与 clause chunk，并使用 RRF 融合排序
4. **Generate**：AnswerAgent 组合两类证据生成结构化答案，并输出多条 citations
5. **Verify**：VerificationPipeline 检查 evidence/citation coverage/一致性；
   - PASS：返回 Complete
   - RETRY：回到 Retrieve 重新检索/生成
   - REJECT：拒答并说明缺乏证据


---

## 8. Retrieval Abstraction

> 本版本（V3）做一次架构收敛：**MVP 使用 LlamaIndex 作为 RAG Framework**。
>
> 保留 Hybrid Retrieval 的思想，但不再自研 RetrievalStrategy/HybridMerge/CitationQuery 等通用框架能力。
>
> 仍保留自定义实现的核心模块（体现 Agent 能力与业务价值）：
> - DocumentParser
> - MinerU v2 结构化 ingest（`MinerUDocumentParser` / `MinerUV2StructuredChunker`）
> - PlannerAgent
> - VerificationPipeline
> - Domain Profile
> - LangGraph Workflow

### 8.1 LlamaIndex Retrieval Layer（MVP）

MVP 的检索层建议以 LlamaIndex 组件组合实现：

- **VectorStoreIndex**：向量索引（MVP：FAISS）
- **BM25Retriever**：关键词/条款号检索（用于补足精确匹配）
- **RRF Fusion（MVP）**：将 BM25 与 Vector 两路结果做融合排序（本项目仅保留这一层排序，不引入额外 reranker）

> 说明：citatons 由 AnswerAgent 基于检索到的 evidences 生成，并在 Verification 中做最小证据校验。

### 8.2 Hybrid Retrieval（思想保留，基于 LlamaIndex 落地）

- **目标**：同时覆盖语义召回（向量）与精确命中（BM25：条款号、关键词、表格列名等）
- **实现**：BM25 + Vector 两路召回后，使用 **RRF** 融合排序作为最终排序（MVP 不再引入额外 reranker）

### 8.2.1 BM25（实现说明）

- 使用 `llama_index.retrievers.bm25.BM25Retriever`（底层 bm25s）。
- MVP 不做自定义分词/Query 归一化；条款号的可检索性来自 chunk 文本本身（chunk 内容以条款标题开头）。
- BM25 索引在 ingest 阶段持久化到 `artifacts\\index\\<doc_id>\\bm25\\`，ask 阶段优先加载，避免冷启动重建。

### 8.3 检索链路（与 Agent Workflow 对齐）

```
Question
  → PlannerAgent（拆解/提示表格与条款目标）
  → LlamaIndex Retriever（VectorStoreIndex + BM25Retriever + RRF Fusion）
  → AnswerAgent（强制输出 citations）
  → VerificationPipeline（PASS / RETRY / REJECT）
```

**关于 Security（本题 MVP 边界）：**

- 本次笔试 MVP **不实现权限系统**（无 RBAC/ABAC/OIDC/JWT/SSO）。
- 仍保留 Security Metadata Schema 与抽象（见第 12 章），并建议 **按 doc_id/version 做索引隔离**，避免跨文档数据混入。
- Future（生产）再引入“检索前过滤”（如远程向量库 metadata filter），并将策略中心/鉴权系统落地。

### 8.4 Reranking（RRF Only, MVP）

- 本项目 MVP **仅保留 RRF 融合排序**（BM25 + Vector）作为最终排序。
- 不再引入任何额外 reranker（heuristic 或模型级），以降低依赖与调参成本。
- Future：如验证 RETRY/REJECT 比例过高，可再引入专用 reranker（不在本次 MVP 范围）。

---

## 9. Verification Pipeline（以当前代码为准）

实现位置：`src\\agents\\verification_agent.py`

### 9.1 校验规则

1. **MinCitations**
   - `len(citations) < min_citations` → `RETRY`（未达最大重试）或 `REJECT`（已达最大重试）

2. **QuotedTerm（可选）**
   - 若问题包含引号（例如 `“…”` 或 `"..."`），要求：
     - `answer` 必须包含该引号内容
     - 且至少 1 条 `citation.snippet` 也包含该内容

3. **NumericUnit（可选）**
   - 当 `numeric_unit_required=true` 时，对“数值 + 单位”类问题做最小落地校验：
     - `answer` 中出现数值/单位模式
     - 且至少 1 条 `citation.snippet` 命中数值/单位模式

### 9.2 输出结构（`VerificationResult`）

- `status`: PASS / RETRY / REJECT
- `has_evidence`: bool
- `hallucination_risk`: LOW / HIGH
- `should_refuse`: bool
- `reasons`: list[str]

---

## 10. LLM Adapter（多模型适配）

> 这是本系统适配不同大模型的核心抽象。**Agent 只依赖 LLMAdapter 接口，不直接调用任何 SDK。**

### 10.1 接口定义

```python
# src/adapters/llm/base.py

@dataclass
class ChatMessage:
    role: str
    content: str

class LLMAdapter:
    def chat(self, messages: list[ChatMessage], temperature: float = 0.2) -> str:
        ...

class EmbeddingAdapter:
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        ...
```

### 10.2 适配器实现

| 适配器 | 支持模型 | 配置 Key |
|--------|---------|---------|
| `openai_compatible` | 任意 OpenAI-compatible Chat/Embeddings（OpenAI / DeepSeek / vLLM OpenAI server 等） | `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL` |
| `azure_openai_aad` | Azure OpenAI（DefaultAzureCredential / AAD token） | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_VERSION`, `AZURE_OPENAI_CHAT_DEPLOYMENT`, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`, `AZURE_OPENAI_SCOPE` |

> MVP 说明：为收敛实现复杂度，本次笔试实现 **两种最小适配**：
>
> - `openai_compatible`：OpenAI / DeepSeek / vLLM OpenAI server 等
> - `azure_openai_aad`：Azure OpenAI + DefaultAzureCredential（Entra ID / AAD token）
>
> 两者均通过配置切换；优先保证 CLI/API 可复现与可测试。

### 10.3 配置驱动

```yaml
# config/default.yaml（MVP）
llm:
  provider: ${LLM_PROVIDER}  # openai_compatible | azure_openai_aad
  base_url: ${OPENAI_BASE_URL}
  api_key: ${OPENAI_API_KEY}
  model: ${OPENAI_MODEL}

embedding:
  provider: openai_compatible
  model: ${OPENAI_EMBEDDING_MODEL}

azure_openai:
  endpoint: ${AZURE_OPENAI_ENDPOINT}
  api_version: ${AZURE_OPENAI_API_VERSION}
  chat_deployment: ${AZURE_OPENAI_CHAT_DEPLOYMENT}
  embedding_deployment: ${AZURE_OPENAI_EMBEDDING_DEPLOYMENT}
  scope: ${AZURE_OPENAI_SCOPE}
```

### 10.4 切换示例

```bash
# 仅举例：切换不同 OpenAI-compatible 网关/厂商
set LLM_PROVIDER=openai_compatible
set OPENAI_BASE_URL=https://api.deepseek.com/v1
set OPENAI_MODEL=deepseek-chat
python -m interfaces.cli.main ask --doc-id gbt-1568-2008 --question "键的抗拉强度要求？"

set LLM_PROVIDER=openai_compatible
set OPENAI_BASE_URL=https://api.openai.com/v1
set OPENAI_MODEL=gpt-4o-mini
python -m interfaces.cli.main ask --doc-id gbt-1568-2008 --question "键的抗拉强度要求？"

# Azure OpenAI (AAD via DefaultAzureCredential)
set LLM_PROVIDER=azure_openai_aad
set AZURE_OPENAI_ENDPOINT=https://<your-resource>.openai.azure.com
set AZURE_OPENAI_CHAT_DEPLOYMENT=<chat-deploy>
set AZURE_OPENAI_EMBEDDING_DEPLOYMENT=<embedding-deploy>
set AZURE_OPENAI_API_VERSION=2024-02-15-preview
python -m interfaces.cli.main ask --doc-id gbt-1568-2008 --question "键的抗拉强度要求？"
```

---

## 11. Domain Profile System（以当前代码为准）

配置文件：`config\\domain_profiles\\standard.yaml`（当前仅实现并使用 `standard`）。

### 11.1 配置项

- `chunking.max_section_chars`：StructuredChunker 的章节聚合上限（超长章节会按子标题递归拆分）
- `verification.numeric_unit_patterns`：VerificationAgent 的“数值+单位”正则模式
- `retrieval.table_boost` / `retrieval.clause_first_boost`：当前仅保留在配置中，**未接入检索链路**（MVP 以 Vector+BM25+RRF 为准）

### 11.2 领域路由

- `src\\agents\\domain_router_agent.py`：当前恒返回 `standard`
- `src\\workflows\\qa_graph.py`：优先使用 ingest 写入 registry 的 `domain`；若缺失则调用 DomainRouterAgent

---

## 12. Security & Authorization（以当前代码为准）

- MVP 不实现权限系统（RBAC/ABAC/OIDC/JWT/SSO 均不落地）。
- 当前检索链路**不做**基于 metadata 的访问控制过滤。
- 仅保留可扩展的 metadata schema 作为 Future 扩展点（例如：`owner` / `allowed_roles` / `allowed_groups`）。
- 当前 chunk/node 的 metadata 主要用于引用与回溯：`document_id/version/chunk_id/page_start/page_end/clause_no/section_path/source/bbox`。

---

## 13. Observability（以当前代码为准）

### 13.1 TraceId / QuestionId

- `trace_id` / `question_id` 由 `src\\observability\\tracer.py` 生成。
- CLI 与 API 的输出会返回 `trace_id` / `question_id`，用于问题回放与排查。

### 13.2 结构化日志

- `src\\observability\\logger.py::setup_logging()` 启用 JSON 日志。
- 日志字段以当前实现为准（示例字段：`ts/level/msg/logger`）。
- 对第三方库日志做了降噪（例如 transformers/bm25/azure.identity/faiss）。

---

## 14. Configuration Governance（以当前代码为准）

- 配置文件：
  - `config\\default.yaml`
  - `config\\domain_profiles\\standard.yaml`
- 加载逻辑：`src\\shared\\config.py`
  - 支持 `${ENV_VAR}` 插值
  - 自动读取 `.env`（若存在）
- 当前不实现：`config_version`、独立 `retrieval.yaml/agent.yaml/verification.yaml`、nested override（如 `RETRIEVAL__TOP_N`）。

---

## 15. Evaluation Framework（以当前代码为准）

### 15.1 Golden Dataset

数据集文件：`evaluation\\golden_dataset.jsonl`

- 字段（按当前实现读取）：`id`（可选）、`question`、`expect_refuse`（可选）、`tags`（可选）

### 15.2 评估逻辑

实现：`src\\evaluation\\runner.py`

- 对每个问题调用 `QAService.ask(debug=False)`
- 通过/失败判定：
  - 若 `expect_refuse=true`：要求 `verification.should_refuse=true`
  - 若 `expect_refuse=false`：要求
    - `verification.should_refuse=false`
    - `citations` 非空
    - 并通过 tag 驱动的最小质量检查（例如：`table` 标签要求存在 `clause=TABLE` 的 citation）

### 15.3 运行方式

```bash
python -m interfaces.cli.main eval --doc-id gbt-1568-2008 --dataset evaluation\\golden_dataset.jsonl
```

---

## 16. Deployment（以当前代码为准）

### 16.1 环境变量（`.env` / `.env.example`）

- `LLM_PROVIDER`: `openai_compatible` | `azure_openai_aad`
- OpenAI-compatible：`OPENAI_BASE_URL` / `OPENAI_API_KEY` / `OPENAI_MODEL` / `OPENAI_EMBEDDING_MODEL`
- Azure OpenAI（AAD）：`AZURE_OPENAI_ENDPOINT` / `AZURE_OPENAI_API_VERSION` / `AZURE_OPENAI_CHAT_DEPLOYMENT` / `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` / `AZURE_OPENAI_SCOPE`
- 运行参数：`ARTIFACTS_DIR` / `LOG_LEVEL`

### 16.2 本地运行（CLI）

- Ingest：`python -m interfaces.cli.main ingest --pdf <path> --doc-id <doc_id> --domain standard`
- Ask：`python -m interfaces.cli.main ask --doc-id <doc_id> --question "..." --debug`
- Eval：`python -m interfaces.cli.main eval --doc-id <doc_id> --dataset evaluation\\golden_dataset.jsonl`

### 16.3 API

- 启动：`python -m interfaces.api.main`（当前绑定 `127.0.0.1:8000`）
- 接口：
  - `POST /api/ingest`
  - `POST /api/ask`

### 16.4 Docker

- `docker-compose.yml` 存在并会构建镜像/挂载 `./artifacts`。
- 由于当前 `interfaces.api.main` 在 `__main__` 下绑定 `127.0.0.1`，容器端口对宿主可达性需按实际运行方式验证。

---

## 17. AI Usage Documentation

> 完整内容见 `docs/ai_usage.md`，以下为核心摘要（以当前仓库实现为准）。

### 17.1 使用工具清单

- GitHub Copilot CLI：代码骨架/重构、重复性代码生成、单测补齐
- 大模型对话工具：设计文档收敛、ADR 文字起草、边界条件梳理

### 17.2 AI 参与的关键环节

- **架构收敛**：将检索/索引能力收敛到 LlamaIndex（见 ADR-007），同时保留 Agent Workflow + VerificationPipeline + Domain Profile。
- **实现加速**：MinerU v2 结构化 ingest（content_list_v2.json → StructuredChunk）、检索层（FAISS + BM25 → RRF）与 CLI/API 入口的实现。
- **测试与校验**：通过 `pytest` + `interfaces.cli.main ingest/ask/eval` 端到端验证；人工抽查 citations 与 verification 决策是否合理。

### 17.3 如何对 AI 输出负责

- 不直接信任答案：必须携带 citations，并由 VerificationPipeline 判定 PASS/RETRY/REJECT。
- 不直接信任代码：必须通过测试与可复现命令验证后再合并。
- 不提交敏感信息：仅提交 `.env.example` 模板，运行时用环境变量注入。

---

## 18. Demo Materials Guide

> 对应笔试提交要求：演示材料（5–10 分钟视频或清晰截图）。

### 18.1 建议演示顺序

1) **Ingest（解析 + 建库）**

- `python -m interfaces.cli.main ingest --pdf <path> --doc-id <doc_id> --domain standard`
- 关键产物（用于展示解析/分块与可追溯性）：
  - `artifacts\\ingest\\<doc_id>\\structured_chunks.jsonl`
  - `artifacts\\ingest\\<doc_id>\\document_tree.json`
  - `artifacts\\index\\<doc_id>\\`（包含向量索引持久化与 `bm25\\` 持久化）

2) **Ask（含检索日志与自检闭环）**

- `python -m interfaces.cli.main ask --doc-id <doc_id> --question "..." --debug`
- 日志与输出需体现：
  - **BM25 + 向量语义**两路召回
  - **RRF 融合排序**（无额外 reranker）
  - citations（页码/条款/片段）与 verification（PASS/RETRY/REJECT）

3) **Eval（回归与可靠性验证）**

- `python -m interfaces.cli.main eval --doc-id <doc_id> --dataset evaluation\\golden_dataset.jsonl`

4) **API（可选）**

- `python -m interfaces.api.main` 后，通过 `/docs` 或 `POST /api/ask` 体验。

### 18.2 截图清单

1. ingest 日志（MinerU 解析 + StructuredChunk 产物路径）
2. structured_chunks.jsonl 中 TEXT/TABLE 的片段截图（展示 metadata：page/clause/section_path 等）
3. ask 的输出截图（answer + citations + verification + debug trace）
4. retrieval_pipeline 日志截图（bm25/vector + fusion=rrf + top_k）
5. eval 输出截图（指标汇总）
6. API Swagger UI 请求/响应截图（可选）

---

## 19. 业务场景迁移方案

> 目标：迁移到金融/合规/合同/手册等场景时，尽量不改动 Agent Workflow 主流程，仅通过配置与数据驱动适配。

### 19.1 迁移步骤（通用，当前实现支持）

1. 新增/修改 `config\\domain_profiles\\<domain>.yaml`（尤其是 verification 的数值+单位规则、拒答阈值等）。
2. 准备对应的评估集：`evaluation\\golden_dataset_<domain>.jsonl`（至少包含：表格问题 + 无答案问题）。
3. 重新 ingest：`python -m interfaces.cli.main ingest --pdf <path> --doc-id <doc_id> --domain <domain>`。
4. 回归评估：`python -m interfaces.cli.main eval --doc-id <doc_id> --dataset evaluation\\golden_dataset_<domain>.jsonl`。

### 19.2 LLM/Embedding 切换

- 当前通过 `LLM_PROVIDER` 在 `openai_compatible` 与 `azure_openai_aad` 之间切换；ingest/ask 阶段的 embedding 与 LLM provider 保持一致。

---

## 20. MVP vs Future Scope

### 20.1 MVP（笔试必须实现）

- [x] PDF Parsing（扫描版 PDF 走 MinerU v2，产出结构化 content_list_v2.json）
- [x] Structured Ingestion（content_list_v2.json → StructuredChunk，包含 TEXT/TABLE）
- [x] **LlamaIndex**（RAG Framework）
- [x] **FAISS**（MVP 向量库，本地可复现）
- [x] **Hybrid Retrieval**（BM25 + Vector 两路召回）
- [x] **Ranking**（RRF Only：BM25 + Vector 融合排序；无额外 reranker）
- [x] LangGraph QA Workflow（Route → Plan → Retrieve → Generate → Verify，含重试闭环）
- [x] Citation（可追溯：doc_id/page/clause/chunk_id/snippet）
- [x] Verification（PASS/RETRY/REJECT；最小可落地规则）
- [x] Evaluation Framework（golden dataset + `interfaces.cli.main eval` 可运行）
- [x] Domain Profile（至少 `standard.yaml`）
- [x] 可复现入口（`interfaces.cli.main ingest/ask/eval` + `.env.example`）
- [x] 可观测性（结构化日志；检索日志体现 bm25/vector + fusion=rrf）

> 安全范围说明：MVP 仅保留 Security Metadata Schema 与抽象边界，不实现任何鉴权系统。

### 20.2 Future Scope（仅保留设计，笔试不要求实现）

> 设计预留扩展点，但不属于本次 4–6 小时 MVP。

- [ ] **Qdrant**（生产级向量库）
- [ ] **Milvus**（生产级向量库）
- [ ] **RBAC** / **ABAC**（策略中心）
- [ ] **OIDC** / **JWT** / **SSO**（企业身份与接入）
- [ ] **Enterprise Authorization**（统一鉴权服务 + 审计 + 管理台）
- [ ] **Multi-Tenant Security**（多租户隔离与数据分级落地）
- [ ] MCP 工具化（`tools/mcp/`）
- [ ] 多文档推理（跨文档一致性/冲突检测）
- [ ] Human-in-the-Loop（关键问题人工审核）
- [ ] 生产级监控（Prometheus + OpenTelemetry + Grafana）
- [ ] React 前端（citations 高亮 + 表格定位）
- [ ] 知识图谱（实体/关系/条款义务抽取）

---

## 21. MVP Boundary

为便于笔试评审与实现收敛，补充一份 **MVP 边界清单**（与 20.1/20.2 保持一致）：

**MVP 必须实现：**

- MinerU v2 结构化解析（content_list_v2.json）
- StructuredChunk 分块（TEXT/TABLE）
- LlamaIndex（FAISS + BM25）
- Hybrid Retrieval（BM25 + Vector）
- Ranking：RRF Only（无额外 reranker）
- LangGraph Workflow + VerificationPipeline
- Citation + 基本拒答能力
- Evaluation（golden dataset + CLI 可运行）

**Future：**

- Qdrant / Milvus
- Enterprise Security（RBAC/ABAC/OIDC/JWT/SSO 等）
- MCP 工具化
- Knowledge Graph

---

## 附录 A：文件依赖关系图

```
.env → config/default.yaml → config/domain_profiles/*.yaml

PDF
  → src/application/ingest_service.py
  → src/ingest/mineru_v2_document_parser.py  （MinerU v2 content_list_v2.json → DocumentTree）
  → src/ingest/structured_chunker.py         （DocumentTree → StructuredChunk）
  → src/retrieval/node_conversion.py         （StructuredChunk → LlamaIndex TextNode）
  → src/retrieval/llamaindex_layer.py        （构建/加载：FAISS 向量索引 + BM25 持久化）
  → artifacts/ingest/<doc_id>/（structured_chunks.jsonl, document_tree.json）
  → artifacts/index/<doc_id>/（向量索引持久化 + bm25/）

interfaces/cli/main.py 或 interfaces/api/main.py
  → src/application/qa_service.py
  → src/workflows/qa_graph.py
  → src/agents/*.py
  → src/retrieval/*.py
  → src/adapters/*
```

---

## 附录 B：README.md 必须包含的章节

```markdown
## Quick Start（包含 docker-compose 和本地两种方式）
## Environment Setup（.env 配置说明，含各 LLM provider 示例）
## Ingest PDF（导入文档命令）
## Run QA（CLI + API 示例）
## Run Evaluation（eval 脚本命令 + 示例输出）
## Project Structure（目录说明）
## Architecture（核心设计链接到 DESIGN_FINAL.md）
## AI Usage（链接到 docs/ai_usage.md + 一句话摘要）
## Design Decisions（链接到 docs/adr/）
## Known Limitations（未完成项 + 原因 + 改进方向）
## Demo Screenshots（截图或视频链接）
```

---

*DESIGN_FINAL.md — 由 V1–V6 收敛，融合最佳架构决策，面向可运行、可评估、可演进的 Agent Doc QA 原型。*

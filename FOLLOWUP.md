# FOLLOWUP


约 45 分钟（阅读问题 → 对齐当前实现 → 输出可直接提交的回答稿）。

---

## 1. 作业补充确认题（对应 `docs/exam_补充确认题.md`）

### 1) 如果这套系统后续由我负责

**我对当前系统的判断（基于当前仓库实现）：**

- **已经可用/可交付演示的部分**
  - 扫描 PDF 类型判断与解析后端选择（`src/ingest/document_parser.py`）：auto 模式基于 text-layer 字符数做 scanned 检测。
  - 扫描 PDF 的结构化解析与分块：MinerU v2 输出 `content_list_v2.json` 作为真源 → `DocumentTree` → `StructuredChunk(TEXT/TABLE)`（`src/application/ingest_service.py` + `src/ingest/mineru_v2_document_parser.py` + `src/ingest/structured_chunker.py`）。
  - 可检索知识库：LlamaIndex 持久化索引（FAISS）+ BM25（持久化到 `index_dir/bm25`），检索端做向量/词法双路召回，再用 **RRF-only** 融合排序（`src/retrieval/llamaindex_layer.py`）。
  - 问答闭环：LangGraph 工作流 `Route → Plan → Retrieve → Generate → Verify`，Verification 给出 PASS/RETRY/REJECT（`src/workflows/qa_graph.py` + `src/agents/verification_agent.py`）。
  - 可复现入口：CLI `interfaces.cli.main ingest/ask/eval` + golden dataset（`evaluation/golden_dataset.jsonl`）。

- **还不能让我“放心交付”的部分（需要明确风险）**
  - 解析质量依赖 MinerU/OCR 与 PDF 类型差异：对于不同扫描质量、复杂版式、跨页表格/标题不规范文档，章节层级与表格归属可能波动，需要更系统的质量评估与回归集。
  - 评价体系偏 MVP：当前 eval 偏“自检型”（依赖 citations + verification 的最小规则），缺少更细粒度的效果指标（例如检索召回、引用命中率、表格定位正确率、拒答准确率）。
  - 生产化能力未覆盖：权限系统/多租户/审计/配额、并发与缓存、资源隔离等不在 MVP 范围内，需要在试用/上线前补齐。

- **下一步优先做什么（按收益/风险排序）**
  1. **补齐“可量化的效果评估”**：拆分检索层指标（Recall@K、BM25 vs Vector 贡献、RRF 后命中率）+ 生成层/拒答指标（No-answer accuracy、引用覆盖率、数值单位一致性命中率）。
  2. **把 ingest 的结构化质量做可回归**：为标题/条款/表格归属建立小规模标注集与对比脚本。
  3. **性能与可用性**：确保 `ask` 冷启动可控（BM25 已持久化），再补上缓存策略（按 doc_id 缓存 index/bm25）与常见故障的降级路径。

### 2) 如果要给客户试用

我会优先和产品/客户/技术负责人确认（尽量把“模糊目标”落成“可验收交付”）：

- **目标与边界**
  - 使用场景：标准/规范/手册/合同/合规？需要“精确引用”还是“概括总结”？
  - 是否允许拒答：无答案必须拒答还是可以给建议？
  - 输出格式：是否要求结构化 JSON、是否需要“条款号/页码/表格定位”。

- **数据与合规**
  - 文档来源/敏感等级；是否允许外部模型调用还是调用私有化模型。
  - 是否需要脱敏、数据留存周期、是否需要审计日志。

- **验收标准（建议三类指标）**
  1) **效果**：Top-K 引用命中率、表格问答正确率、拒答准确率。
  2) **可靠性**：verification PASS/RETRY/REJECT 的分布是否符合预期（不应“高幻觉但通过”）。
  3) **性能**：P95 延迟、单文档/多文档规模下的吞吐与成本。

- **第一版交付范围（我建议）**
  - 单文档为主（或小规模文档集），主打“可追溯引用 + 可拒答 + 可回归评估”。
  - 不承诺复杂权限/多租户；但保留 metadata schema 以便后续扩展。

### 3) 如果要保证质量和稳定性

- **我会怎么验证系统可靠**
  - **端到端回归**：固定一套 golden dataset（包含：表格问题 + 无答案问题 + 数值单位问题 + 模糊问题），每次改动必须跑 `python -m interfaces.cli.main eval ...`。
  - **检索侧可解释性**：要求每次 ask 都能从日志看到 `retrieval_pipeline`（bm25/vector 是否启用、命中数、fusion=rrf、top_k），并在 debug 输出中保留每个 sub-question 的 trace。
  - **自检策略**：当前 VerificationPipeline 以“最小可落地规则”为主（引用数阈值 + 引号词一致性 + 数值单位一致性）。我会把“失败原因分桶”做成可统计的 reasons 分布，用于定位系统性问题。

- **演示/生产前出现问题时如何排查与止损**
  1) 先按 trace_id 定位一次 ask 的完整链路（domain routing / planner sub-questions / retrieval hits / citations / verification reasons）。
  2) 判断是 ingest（结构化/分块）问题，还是 retrieval（召回/融合）问题，还是 generation（回答组织）问题。
  3) **止损策略**（短期）：
     - 解析不稳定：临时收敛 chunk 粒度（减少跨页/跨层级误归属造成的噪声），并提高 verification 拒答/重试阈值。
     - 检索不稳定：提高 top_k、调整 fusion_top_k；必要时先只保留“更稳定的一路”（例如 vector-only 或 bm25-only）做紧急演示（并在输出中标注限制）。

### 4) 如果时间有限

我会用“先保证闭环可用 + 可测 + 可解释”的策略推进：

- **必做**：稳定 ingest（结构化 chunk 可检查）、稳定检索（bm25+vector+rrf 日志可解释）、稳定拒答（verification 能挡住无依据回答）、最小可回归（golden dataset）。
- **可延后**：复杂 reranker、复杂权限系统、前端可视化、全套监控平台。
- **风险同步**：把不确定性（例如 MinerU 版本/依赖、复杂表格解析）明确写入 Known Limitations，并给出可运行的替代/降级路径。

### 5) 你会如何使用 AI 或智能体工具

- **我会让 AI 帮我做**
  - 生成重复性代码骨架（CLI/API、DTO、日志结构、简单单测骨架）。
  - 生成 ADR/设计说明的初稿，再由我对齐到“当前实现”。
  - 辅助做回归用例扩展（新增 bad case、补齐表格/拒答用例）。

- **我一定会自己把关的**
  - 任何“效果结论”：必须能被 citations 与 eval 复现。
  - 任何“生产风险相关”的改动：鉴权/日志/数据留存/安全边界。
  - 任何“检索/分块”核心逻辑：必须过回归集，并能解释为什么更好。

### 6) 补充一个真实例子

结合本次作业：

- **情况**：从“能跑 demo”走向“可交付的工程原型”，核心难点不是多写功能，而是做出“可解释 + 可回归 + 可拒答”的闭环；同时需要在 4–6 小时约束下做架构收敛。
- **我的判断**：优先保证结构化 ingest（MinerU v2 → StructuredChunk）与检索链路可复现（BM25+Vector → RRF-only），把复杂 reranker/权限系统放到 Future Scope。
- **推进方式**：
  - 先把 ingest 输出固定为结构化产物（可落盘检查），再做索引与检索持久化加速。
  - 再把检索日志与 debug trace 做出来，用于定位 bad case。
  - 最后用 golden dataset 做回归，确保无答案问题能被 verification 拦住。
- **结果**：形成可运行 CLI 闭环（ingest/ask/eval），并且检索链路与自检决策可解释（日志 + debug）。

### 7) 如果文档章节层级解析不对

**我会按“定位→修复→验证→回归”的方式处理：**

- **定位**
  - 先看 `artifacts/ingest/<doc_id>/parse_report.json`：确认 scanned 判断、后端选择是否正确。
  - 再看 `artifacts/ingest/<doc_id>/document_tree.json`：检查标题 level、条款归属、表格挂载到哪个节点。
  - 抽查 `structured_chunks.jsonl`：核对 chunk 的 `title/clause_no/page_start/page_end/section_path` 是否符合预期。

- **判断影响范围**
  - 统计：有多少 chunk 的 clause_no 缺失/错位、表格 chunk 被挂错 section 的比例、跨页标题导致的 section_path 异常。
  - 观察 retrieval：错误层级是否导致 BM25 命中偏移（例如查 5.1 却命中到 5.2）。

- **修复方案（分短期/长期）**
  - 短期止损：
    - 降低结构依赖：对疑似错误层级节点，按“页内/相邻页窗口”重新聚合，减少错误 parent-child 关系带来的噪声。
    - chunk 粒度收敛：通过 `structured_section_max_chars` 控制过长 section 的切分，减少跨段落串联。
  - 长期稳定：
    - 为“标题识别/层级推断/表格归属”建立小标注集（几十页即可），把结构化质量变成可回归指标。
    - 在 `MinerUV2StructuredChunker` 增加规则：标题显式性、条款号正则、跨页续行的合并策略、表格 caption 绑定等。

- **验证修复是否有效**
  - 增加“结构化回归集”：对比修复前后的 document_tree 差异（关键节点层级、表格归属）。
  - 增加“效果回归集”：重点看表格问题与条款定位问题的 citations 是否更稳定。

### 8) 如果系统效果不稳定

我认为最可能影响效果的因素是：**OCR/结构化分块误差 → 检索召回偏移 → 生成阶段虽然有引用但引用不覆盖关键点**。

- **定义评价标准（分层）**
  1) 检索层：Recall@K（是否能召回包含关键条款/表格的 chunk）、table 命中率。
  2) 生成层：答案是否覆盖问题要点（可先用人工小样本评估）。
  3) 可靠性：拒答准确率、verification reasons 分布（是否经常 numeric_unit_not_supported）。

- **收集 bad case**
  - 从 debug trace 抽取：planner 的 sub-questions、每个 query 的 retrieval hits、最终 citations。
  - 分类：OCR 错字/漏字、chunk 归属错、BM25 词法命中偏差、向量语义误召回、RRF 融合后排序不稳定。

- **定位原因与优化尝试（优先做低成本可验证项）**
  - 先调参：top_k / fusion_top_k、结构化 chunk 长度、表格 chunk 的组织方式（让表头/字段名更容易被 BM25 命中）。
  - 再做策略：对“表格问题”显式加权（当前 domain_profile 有 table_boost 预留，后续可落地到检索融合/去重逻辑）。
  - 必要时再引入更复杂组件（例如 reranker/查询改写），但我会把它们放在“已验证收益后再引入”的路线里。

- **判断优化是否真的有效**
  - 必须在固定回归集上看到指标提升（例如表格问题命中率/拒答准确率提升），并且没有明显副作用（例如误拒答暴增或延迟不可接受）。

---

## 2. 工作方式补充（对应 `docs/exam_工作方式确认题.md`）

### 1) 遇到不清楚但又比较急的需求

- 先把“模糊目标”拆成：目标/非目标、使用者、输入数据范围、输出形态、验收标准（最好写成 1 页纸）。
- 用 0.5–1 天做一个可跑的“第一版闭环”（哪怕能力弱），尽快让产品/客户看到并给反馈。
- 每一轮迭代只引入一个关键变量（例如先稳定解析，再调检索，再调拒答），避免方向漂移。

### 2) 关键节点前发现问题（周五晚发现，周一要演示）

- 先分级：是否影响核心演示路径、是否有数据安全风险、是否有可临时绕过/降级方案。
- 立刻同步风险与备选方案（给产品/客户成功预期）：
  - A 方案：修复（给出预计完成时间与回归验证方式）
  - B 方案：降级（保证演示不翻车，但明确能力限制）
- 我会优先投入到“可复现 + 可验证修复”的部分：写最小复现、加回归用例、修复后跑回归。

### 3) 沟通中出现分歧

- 先对齐事实与约束（数据、时间、成本、合规），把分歧点写成可验证的假设。
- 用小实验/最小 demo 验证（例如用 10 条问题对比两种方案的命中率/拒答率），用结果推进决策。
- 沟通时保持节奏：明确“决策时间点”和“谁拍板”，避免无限讨论。

### 4) 多件事情同时压过来

- 用优先级框架：P0（线上/演示必挂）> P1（影响质量但可绕过）> P2（体验/优化）。
- 时间盒推进：每件事先拿到“可交付的最小结果”，再做优化。
- AI/Agent 的使用：
  - 让 AI 帮我生成样板代码/测试骨架/文档草稿；
  - 我一定复查：关键逻辑、边界条件、日志/监控、所有对外接口契约。

### 5) 讲一个真实例子

- 例子（结合本次作业）：在时间紧的情况下，从“能跑”推进到“可解释、可测试、可拒答”的闭环。
- 做法：先固定 ingest 真源与可检查产物（document_tree / structured_chunks），再把检索链路收敛为 BM25+Vector→RRF-only 并持久化 BM25 提升速度，最后用 golden dataset + verification reasons 做回归与定位。
- 结果：演示链路更稳、问题更可定位、改动更可回归。

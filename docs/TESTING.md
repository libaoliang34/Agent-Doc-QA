# 测试说明（Testing Guide）— Agent Doc QA (MVP)

本文档用于按笔试题要求，对“扫描 PDF 文档问答 Agent”进行可复现的功能测试与回归测试。

## 1. 测试范围

覆盖以下关键能力：

- **解析策略**：判断 PDF 类型并选择解析策略（本 MVP ingest 使用 MinerU v2 结构化输出完成 OCR + 表格结构化 + 分块）。
- **内容抽取**：正文 OCR、条款/编号信息、表格信息（失败可降级）。
- **知识库构建**：chunk → embedding → 索引；检索支持 Hybrid（Vector + BM25）与融合排序（RRF）。
- **检索问答**：Evidence-first 生成答案，返回 citations（页码/条款/片段）。
- **可靠性自检**：无证据/一致性风险 → 重试或拒答（no_answer）。
- **评估与回归**：golden dataset 批量跑通，输出通过率与失败原因。

## 2. 环境与前置条件

- Python 3.10+
- 已安装依赖：

```powershell
pip install -r requirements.txt
pip install -r requirements.txt -r requirements-dev.txt
```

- 配置 `.env`：

```powershell
Copy-Item .env.example .env
```

> 说明：`ingest` 仅依赖 Embedding（建库）。`ask/eval` 依赖 Embedding（检索）+ LLM（生成/自检）。

## 3. 功能测试（按题目闭环）

### 3.1 Step 1 — Ingest（解析 + 建库）

执行命令：

```powershell
python -m interfaces.cli.main ingest --pdf "data\GBT 1568-2008 键 技术条件.pdf" --doc-id gbt-1568-2008 --domain standard
```

预期结果：
- 控制台显示解析与建库关键日志（OCR/表格/索引构建等）。
- `artifacts/` 下生成解析与索引产物（用于复现与排障；默认已被 .gitignore 忽略）。
- 文档可被后续 `ask/eval` 使用（通过 `doc-id` 关联）。

对应截图：

![Ingest log](images/ingest_log.png)

说明：
- 该截图展示 ingest 从启动到完成的关键日志，用于证明“PDF 解析策略 + OCR/表格抽取 + 建库”链路可运行。

### 3.2 Step 2 — Ask（问答 + 引用 + 自检）

执行命令（示例表格问题）：

```powershell
python -m interfaces.cli.main ask --doc-id gbt-1568-2008 --question "表1中的AQL是多少，同时包装要求有哪些？" --debug
```

预期结果：
- 返回结构化输出（或可读文本），至少包含：
  - `answer`：回答正文
  - `citations`：引用列表（页码/条款/片段 snippet）
  - `verification`：自检结论（PASS/RETRY/REJECT）与理由
- 对表格问题能够检索到 TABLE 相关证据并给出引用。

对应截图：

![Ask output](images/ask.png)

说明：
- 该截图用于证明“检索→生成→引用→自检”的问答闭环。
- 特别关注 citations 中的 `page/clause/snippet` 是否能回溯到文档证据。

### 3.3 Step 3 — Eval（黄金集评估/回归）

评估集：`evaluation/golden_dataset.jsonl`（至少 5 个问题，包含表格问题与无答案问题）

执行命令：

```powershell
python -m interfaces.cli.main eval --doc-id gbt-1568-2008 --dataset evaluation\golden_dataset.jsonl
```

预期结果：
- 脚本逐题运行问答，并输出总体统计（通过率、失败条目、失败原因等）。
- 至少覆盖以下类型：
  - 表格问题（table）
  - 无答案问题（no_answer，期望拒答）
  - 数值问题（numeric）

对应截图：

![Eval output](images/eval.png)

说明：
- 该截图用于证明评估/回归能力可运行，且能对“拒答/引用/结构化字段”做自动检查。

## 4. 测试用例清单（来自 Golden Dataset）

`evaluation/golden_dataset.jsonl` 包含：
- q1（table, clause）：表 1 AQL + 包装要求
- q2（clause）：标记方法（要求条款与页码依据）
- q3（numeric）：表面粗糙度要求
- q4（no_answer）："键的颜色必须为蓝色"（应拒答并说明）
- q5（table）：表 1 抽样方案要点

> 建议在演示时至少口头强调：q4 是“无答案/拒答”用例，用于验证系统不会强行编造。

## 5. 单元/集成测试（pytest）

执行：

```powershell
pytest -q
```

预期结果：
- 所有测试用例通过。
- 单测覆盖：解析策略、表格识别、OCR 封装、自检逻辑、LLM 适配等关键模块。

## 6. 常见问题排查（Troubleshooting）

- **FAISS 安装失败**：优先按 README 中的提示单独安装 `faiss-cpu` 或使用 conda。
- **MinerU / onnxruntime 报错**：Windows 常见为 onnxruntime 版本或 VC++ 运行库问题，按 README 提示处理。
- **无 citations 或自检失败**：
  - 检查是否 ingest 成功并生成索引；
  - 提高检索 top_k（在 `config/default.yaml`）；
  - 对扫描件检查 OCR 置信度与表格解析降级日志。

---

维护建议：
- 每次修改解析/检索/提示词/自检策略后，至少重新跑一遍 `eval`，确保 Golden Dataset 不回退。

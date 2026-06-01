# Agent Doc QA (MVP)

基于扫描 PDF（GB/T 1568-2008）实现一个最小可运行的“文档理解 + 检索问答 + 可靠性验证”Agent 原型。

## Prerequisites

- Python 3.10+
- 一个可用的 **Embedding** Provider（用于建库/检索）
- 一个可用的 **LLM** Provider（用于回答生成/自检）

支持的接入方式：
- **OpenAI-compatible**（API Key，可用于 LLM + Embedding）
- **Azure OpenAI（DefaultAzureCredential / Entra ID）**（用于 LLM；Embedding 走 OpenAI-compatible）

> 说明：`ingest` 仅依赖 Embedding（建库）。`ask/eval/demo` 依赖 Embedding（检索）+ LLM（生成/自检）。

## Quick Start (CLI)

> 检索说明：MVP 使用 **Hybrid Retrieval（Vector + BM25）**，并用 **RRF（Reciprocal Rank Fusion）** 做融合排序；不额外引入独立 reranker，保证链路可复现、依赖更轻。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

或者 Conda 环境
conda create -n agent_doc_qa python=3.11 -y  
conda activate agent_doc_qa  
 
pip install -r requirements.txt

# MinerU is required for ingestion in this MVP (OCR + table structure + structured chunking)
# Windows note: MinerU depends on onnxruntime; if you see model IR/version errors,
# pin onnxruntime to a compatible version (this repo uses onnxruntime==1.18.1).

# 0) Config
Copy-Item .env.example .env

# Option A) OpenAI-compatible
# Edit .env: set OPENAI_API_KEY (and optionally OPENAI_BASE_URL)

# Option B) Azure OpenAI (DefaultAzureCredential / Entra ID)
# 1) Login (local dev)
#    az login
# 2) Edit .env:
#    LLM_PROVIDER=azure_openai_aad
#    AZURE_OPENAI_ENDPOINT=https://<your-resource>.openai.azure.com
#    AZURE_OPENAI_CHAT_DEPLOYMENT=<chat-deployment-name>
#    AZURE_OPENAI_EMBEDDING_DEPLOYMENT=<embedding-deployment-name>
#    AZURE_OPENAI_API_VERSION=2024-02-15-preview

# 1) Ingest
# Place the PDF under data/ (ignored by .gitignore; do not commit copyrighted documents)
# Parser backend: auto | mineru
# Note: the current ingest pipeline uses MinerU v2 structured outputs for chunking.
#       For this MVP, please use scanned PDFs with auto (auto->mineru), or force mineru.
python -m interfaces.cli.main ingest --pdf "data\GBT 1568-2008 键 技术条件.pdf" --doc-id gbt-1568-2008 --domain standard

# Force MinerU backend (recommended for OCR + table structure)
# If MinerU is installed in another environment, set config:
#   ingest.mineru.cli_path: <path-to-mineru.exe>
# Or run mineru-api elsewhere and set:
#   ingest.mineru.api_url: http://127.0.0.1:8000
python -m interfaces.cli.main ingest --pdf "data\GBT 1568-2008 键 技术条件.pdf" --doc-id gbt-1568-2008 --domain standard --parser-backend mineru

# 2) Ask
python -m interfaces.cli.main ask --doc-id gbt-1568-2008 --question "表1中的AQL是多少，同时包装要求有哪些？" --debug

# 3) Eval (self-check based)
python -m interfaces.cli.main eval --doc-id gbt-1568-2008 --dataset evaluation\golden_dataset.jsonl
```

## Demo Script (for screenshots/video)

```powershell
python scripts\demo.py --doc-id gbt-1568-2008 --dataset evaluation\golden_dataset.jsonl --output artifacts\demo\demo_output.md
```

## Quick Start (API)

```powershell
pip install -r requirements.txt
python -m interfaces.api.main
# Open http://127.0.0.1:8000/docs
```

## Run Tests

```powershell
pip install -r requirements.txt -r requirements-dev.txt
pytest -q
```

## Docs

- 设计文档：`docs/DESIGN_FINAL.md`
- ADR：`docs/adr/`
- AI 使用说明：`docs/ai_usage.md`

> 注意：本项目默认按 CPU 跑通；扫描 PDF 的解析统一由 **MinerU** 完成（OCR + 表格结构）。
> 
> FAISS：本项目 **要求使用 FAISS**（MVP boundary），Windows 也同样支持并默认启用。
> 
> - 若 `pip install -r requirements.txt` 未能成功安装 FAISS，请单独尝试：
>   - `pip install faiss-cpu llama-index-vector-stores-faiss`
> - 若 pip 没有对应 wheel（更常见于部分 Windows 版本/架构），建议使用 Conda（更稳）：
>   - `conda install -c conda-forge faiss-cpu`
> 
> 说明：当 `retrieval.require_faiss=true` 且本机缺少 FAISS 依赖时，`ingest` 会直接报错提示安装方式（不会悄悄降级）。
> 
> MinerU（Windows 常见排障）：
> - 若出现 `Unsupported model IR version`，通常是 `onnxruntime` 版本过旧；本项目默认固定 `onnxruntime==1.18.1`。
> - 若出现 `onnxruntime_pybind11_state` DLL 初始化失败，请安装 **Microsoft VC++ Redistributable 2015-2022** 并重启终端。

> 依赖安装提示：如果你的 pip 默认使用清华镜像且下载大轮子超时，可临时使用官方源并加大超时：
> `python -m pip install -r requirements.txt -i https://pypi.org/simple --timeout 300 --retries 5`

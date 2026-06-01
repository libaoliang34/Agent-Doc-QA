from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "msg": record.getMessage(),
            "logger": record.name,
        }
        if hasattr(record, "trace_id"):
            payload["trace_id"] = getattr(record, "trace_id")
        return json.dumps(payload, ensure_ascii=False)


def setup_logging(level: str = "INFO") -> None:
    import os
    import warnings

    # Suppress noisy tokenizer advisory warnings from transformers.
    # This message is produced via transformers' own logger (not Python warnings),
    # so we set both env + transformers verbosity.
    os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")

    root = logging.getLogger()
    root.setLevel(level.upper())

    # Best-effort suppression if any advisory leaks through warnings.
    warnings.filterwarnings(
        "ignore",
        message=r"You're using a .*TokenizerFast tokenizer\..*",
    )

    try:
        import transformers

        transformers.logging.set_verbosity_error()
        transformers.logging.disable_progress_bar()
    except Exception:
        # transformers is optional; ignore if unavailable
        pass

    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())

    root.handlers.clear()
    root.addHandler(handler)

    # Reduce noise from Azure identity chain probing and HTTP logging.
    logging.getLogger("azure.identity").setLevel(logging.WARNING)
    logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(logging.WARNING)

    # faiss tries AVX2 module first; on Windows pip wheels this often isn't shipped.
    # It's not a functional issue (faiss falls back), so keep logs clean.
    logging.getLogger("faiss.loader").setLevel(logging.WARNING)

    # BM25 + transformers can be noisy in CLI; keep logs focused on our pipeline.
    logging.getLogger("bm25s").setLevel(logging.WARNING)
    logging.getLogger("llama_index.retrievers.bm25").setLevel(logging.ERROR)
    logging.getLogger("llama_index.retrievers.bm25.base").setLevel(logging.ERROR)
    logging.getLogger("transformers").setLevel(logging.ERROR)

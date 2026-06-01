from __future__ import annotations

from fastapi import FastAPI

from src.observability.logger import setup_logging
from src.shared.config import load_config

from interfaces.api.routes.ingest import router as ingest_router
from interfaces.api.routes.qa import router as qa_router


def create_app() -> FastAPI:
    cfg = load_config()
    setup_logging(cfg.raw.get("app", {}).get("log_level", "INFO"))

    app = FastAPI(title="Agent Doc QA", version="0.1.0")
    app.include_router(ingest_router, prefix="/api")
    app.include_router(qa_router, prefix="/api")
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("interfaces.api.main:app", host="127.0.0.1", port=8000, reload=False)

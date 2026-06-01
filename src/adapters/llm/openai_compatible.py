from __future__ import annotations

import os
from dataclasses import dataclass

import requests

from src.adapters.llm.base import ChatMessage, EmbeddingAdapter, LLMAdapter
from src.shared.config import AppConfig
from src.shared.exceptions import LLMError


@dataclass
class OpenAICompatibleSettings:
    base_url: str
    api_key: str
    model: str
    embedding_model: str

    @staticmethod
    def from_env() -> "OpenAICompatibleSettings":
        return OpenAICompatibleSettings(
            base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            api_key=os.getenv("OPENAI_API_KEY", ""),
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            embedding_model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
        )

    @staticmethod
    def from_config(cfg: AppConfig) -> "OpenAICompatibleSettings":
        llm_cfg = cfg.raw.get("llm", {})
        emb_cfg = cfg.raw.get("embedding", {})

        # Prefer config (already interpolated from env); fall back to env defaults.
        return OpenAICompatibleSettings(
            base_url=llm_cfg.get("base_url") or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            api_key=llm_cfg.get("api_key") or os.getenv("OPENAI_API_KEY", ""),
            model=llm_cfg.get("model") or os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            embedding_model=emb_cfg.get("model") or os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
        )


class OpenAICompatibleLLM(LLMAdapter):
    def __init__(self, settings: OpenAICompatibleSettings):
        self.settings = settings

    def chat(self, messages: list[ChatMessage], temperature: float = 0.2) -> str:
        if not self.settings.api_key:
            raise LLMError("OPENAI_API_KEY is not set")

        url = self.settings.base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": self.settings.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        if resp.status_code >= 400:
            raise LLMError(f"LLM request failed: {resp.status_code} {resp.text}")

        data = resp.json()
        return data["choices"][0]["message"]["content"]


class OpenAICompatibleEmbedding(EmbeddingAdapter):
    def __init__(self, settings: OpenAICompatibleSettings):
        self.settings = settings

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not self.settings.api_key:
            raise LLMError("OPENAI_API_KEY is not set")

        url = self.settings.base_url.rstrip("/") + "/embeddings"
        payload = {
            "model": self.settings.embedding_model,
            "input": texts,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        if resp.status_code >= 400:
            raise LLMError(f"Embedding request failed: {resp.status_code} {resp.text}")

        data = resp.json()
        return [item["embedding"] for item in data["data"]]

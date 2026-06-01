from __future__ import annotations

from typing import Any

from llama_index.core.embeddings import BaseEmbedding

from src.adapters.llm.base import EmbeddingAdapter


class OpenAICompatibleEmbeddingModel(BaseEmbedding):
    """LlamaIndex BaseEmbedding wrapper.

    This allows using OpenAI-compatible /embeddings without the openai SDK.
    """

    def __init__(self, adapter: EmbeddingAdapter):
        super().__init__()
        self._adapter = adapter

    @classmethod
    def class_name(cls) -> str:
        return "openai_compatible_embedding"

    def _get_text_embedding(self, text: str) -> list[float]:
        return self._adapter.embed_texts([text])[0]

    def _get_text_embeddings(self, texts: list[str]) -> list[list[float]]:
        return self._adapter.embed_texts(texts)

    async def _aget_text_embedding(self, text: str) -> list[float]:
        return self._get_text_embedding(text)

    async def _aget_text_embeddings(self, texts: list[str]) -> list[list[float]]:
        return self._get_text_embeddings(texts)

    def _get_query_embedding(self, query: str) -> list[float]:
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        return self._get_query_embedding(query)

    def to_dict(self, **kwargs: Any) -> dict[str, Any]:
        return {"type": self.class_name()}

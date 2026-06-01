from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ChatMessage:
    role: str
    content: str


class LLMAdapter:
    def chat(self, messages: list[ChatMessage], temperature: float = 0.2) -> str:
        raise NotImplementedError


class EmbeddingAdapter:
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

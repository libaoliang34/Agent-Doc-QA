from __future__ import annotations

import os
import time
from dataclasses import dataclass

import requests

from src.adapters.llm.base import ChatMessage, EmbeddingAdapter, LLMAdapter
from src.shared.config import AppConfig
from src.shared.exceptions import LLMError


@dataclass
class AzureOpenAIADSettings:
    endpoint: str
    api_version: str
    chat_deployment: str
    embedding_deployment: str
    scope: str

    @staticmethod
    def from_env() -> "AzureOpenAIADSettings":
        return AzureOpenAIADSettings(
            endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", ""),
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
            chat_deployment=os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT", ""),
            embedding_deployment=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", ""),
            scope=os.getenv("AZURE_OPENAI_SCOPE", "https://cognitiveservices.azure.com/.default"),
        )

    @staticmethod
    def from_config(cfg: AppConfig) -> "AzureOpenAIADSettings":
        az_cfg = cfg.raw.get("azure_openai", {})
        return AzureOpenAIADSettings(
            endpoint=az_cfg.get("endpoint") or os.getenv("AZURE_OPENAI_ENDPOINT", ""),
            api_version=az_cfg.get("api_version") or os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
            chat_deployment=az_cfg.get("chat_deployment") or os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT", ""),
            embedding_deployment=az_cfg.get("embedding_deployment") or os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", ""),
            scope=az_cfg.get("scope") or os.getenv("AZURE_OPENAI_SCOPE", "https://cognitiveservices.azure.com/.default"),
        )


class _AzureADTokenProvider:
    def __init__(self, scope: str):
        self.scope = scope
        self._credential = None
        self._token = None
        self._expires_on = 0

    def _ensure_credential(self):
        if self._credential is None:
            try:
                from azure.identity import DefaultAzureCredential
            except Exception as e:  # pragma: no cover
                raise LLMError(
                    "azure-identity is required for AzureOpenAIAD. Install: pip install azure-identity"
                ) from e

            # Do not exclude any credential types by default; allow local/dev/prod to work.
            self._credential = DefaultAzureCredential()

    def get_bearer_token(self) -> str:
        # Refresh token if expiring soon.
        now = int(time.time())
        if self._token and (now + 60) < int(self._expires_on):
            return self._token

        self._ensure_credential()
        tok = self._credential.get_token(self.scope)
        self._token = tok.token
        self._expires_on = getattr(tok, "expires_on", now + 300)
        return self._token


class AzureOpenAIADLLM(LLMAdapter):
    def __init__(self, settings: AzureOpenAIADSettings):
        self.settings = settings
        self._token_provider = _AzureADTokenProvider(scope=settings.scope)

    def chat(self, messages: list[ChatMessage], temperature: float = 0.2) -> str:
        if not self.settings.endpoint or not self.settings.chat_deployment:
            raise LLMError(
                "AZURE_OPENAI_ENDPOINT / AZURE_OPENAI_CHAT_DEPLOYMENT is not set (or azure_openai.* config missing)"
            )

        base = self.settings.endpoint.rstrip("/")
        url = (
            f"{base}/openai/deployments/{self.settings.chat_deployment}/chat/completions"
            f"?api-version={self.settings.api_version}"
        )
        payload = {
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }
        headers = {
            "Authorization": f"Bearer {self._token_provider.get_bearer_token()}",
            "Content-Type": "application/json",
        }

        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        if resp.status_code >= 400:
            raise LLMError(f"Azure OpenAI request failed: {resp.status_code} {resp.text}")

        data = resp.json()
        return data["choices"][0]["message"]["content"]


class AzureOpenAIADEmbedding(EmbeddingAdapter):
    def __init__(self, settings: AzureOpenAIADSettings):
        self.settings = settings
        self._token_provider = _AzureADTokenProvider(scope=settings.scope)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not self.settings.endpoint or not self.settings.embedding_deployment:
            raise LLMError(
                "AZURE_OPENAI_ENDPOINT / AZURE_OPENAI_EMBEDDING_DEPLOYMENT is not set (or azure_openai.* config missing)"
            )

        base = self.settings.endpoint.rstrip("/")
        url = (
            f"{base}/openai/deployments/{self.settings.embedding_deployment}/embeddings"
            f"?api-version={self.settings.api_version}"
        )
        payload = {"input": texts}
        headers = {
            "Authorization": f"Bearer {self._token_provider.get_bearer_token()}",
            "Content-Type": "application/json",
        }

        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        if resp.status_code >= 400:
            raise LLMError(f"Azure OpenAI embeddings failed: {resp.status_code} {resp.text}")

        data = resp.json()
        return [item["embedding"] for item in data["data"]]

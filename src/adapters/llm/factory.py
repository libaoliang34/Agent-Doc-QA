from __future__ import annotations

from src.adapters.llm.azure_openai_aad import AzureOpenAIADEmbedding, AzureOpenAIADLLM, AzureOpenAIADSettings
from src.adapters.llm.base import EmbeddingAdapter, LLMAdapter
from src.adapters.llm.openai_compatible import OpenAICompatibleEmbedding, OpenAICompatibleLLM, OpenAICompatibleSettings
from src.shared.config import AppConfig
from src.shared.exceptions import LLMError


def get_provider(cfg: AppConfig) -> str:
    llm_cfg = cfg.raw.get("llm", {})
    return (llm_cfg.get("provider") or "openai_compatible").strip()


def build_llm(cfg: AppConfig) -> LLMAdapter:
    provider = get_provider(cfg)
    if provider == "azure_openai_aad":
        settings = AzureOpenAIADSettings.from_config(cfg)
        return AzureOpenAIADLLM(settings)

    if provider == "openai_compatible":
        settings = OpenAICompatibleSettings.from_config(cfg)
        return OpenAICompatibleLLM(settings)

    raise LLMError(f"Unknown llm.provider: {provider}")


def build_embedding(cfg: AppConfig) -> EmbeddingAdapter:
    provider = get_provider(cfg)
    if provider == "azure_openai_aad":
        settings = AzureOpenAIADSettings.from_config(cfg)
        return AzureOpenAIADEmbedding(settings)

    if provider == "openai_compatible":
        settings = OpenAICompatibleSettings.from_config(cfg)
        return OpenAICompatibleEmbedding(settings)

    raise LLMError(f"Unknown llm.provider: {provider}")

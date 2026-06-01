from __future__ import annotations

from unittest.mock import patch

from src.adapters.llm.azure_openai_aad import AzureOpenAIADEmbedding, AzureOpenAIADLLM, AzureOpenAIADSettings
from src.adapters.llm.base import ChatMessage


class _FakeToken:
    def __init__(self, token: str, expires_on: int):
        self.token = token
        self.expires_on = expires_on


def test_azure_openai_aad_chat_uses_bearer_and_api_version():
    settings = AzureOpenAIADSettings(
        endpoint="https://example.openai.azure.com",
        api_version="2024-02-15-preview",
        chat_deployment="chat-deploy",
        embedding_deployment="emb-deploy",
        scope="https://cognitiveservices.azure.com/.default",
    )

    llm = AzureOpenAIADLLM(settings)

    with patch("azure.identity.DefaultAzureCredential.get_token", return_value=_FakeToken("tok", 9999999999)):
        with patch("requests.post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"choices": [{"message": {"content": "ok"}}]}

            out = llm.chat([ChatMessage(role="user", content="hi")])
            assert out == "ok"

            args, kwargs = post.call_args
            assert "api-version=2024-02-15-preview" in args[0]
            assert "/openai/deployments/chat-deploy/chat/completions" in args[0]
            assert kwargs["headers"]["Authorization"] == "Bearer tok"


def test_azure_openai_aad_embeddings_uses_bearer_and_api_version():
    settings = AzureOpenAIADSettings(
        endpoint="https://example.openai.azure.com",
        api_version="2024-02-15-preview",
        chat_deployment="chat-deploy",
        embedding_deployment="emb-deploy",
        scope="https://cognitiveservices.azure.com/.default",
    )

    emb = AzureOpenAIADEmbedding(settings)

    with patch("azure.identity.DefaultAzureCredential.get_token", return_value=_FakeToken("tok", 9999999999)):
        with patch("requests.post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"data": [{"embedding": [0.1, 0.2]}]}

            vecs = emb.embed_texts(["a"])
            assert vecs == [[0.1, 0.2]]

            args, kwargs = post.call_args
            assert "api-version=2024-02-15-preview" in args[0]
            assert "/openai/deployments/emb-deploy/embeddings" in args[0]
            assert kwargs["headers"]["Authorization"] == "Bearer tok"

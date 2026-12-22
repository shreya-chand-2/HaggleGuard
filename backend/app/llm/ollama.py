"""Ollama local LLM provider adapter."""

from __future__ import annotations

from backend.app.llm.base import BaseLLMClient, LLMBadResponseError, post_json


class OllamaLLMClient(BaseLLMClient):
    """Calls a local Ollama server (/api/chat) with JSON output mode."""

    provider_name = "ollama"

    def __init__(
        self,
        model_name: str = "llama3.2",
        base_url: str = "http://localhost:11434",
        timeout_seconds: float = 20.0,
        max_retries: int = 2,
        base_delay_seconds: float = 0.5,
    ) -> None:
        super().__init__(
            model_name=model_name,
            max_retries=max_retries,
            base_delay_seconds=base_delay_seconds,
        )
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def _generate_raw_json(self, system_prompt: str, user_payload: str) -> str:
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model_name,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_payload},
            ],
        }
        data = post_json(url=url, payload=payload, timeout_seconds=self.timeout_seconds)
        try:
            return str(data["message"]["content"])
        except (KeyError, TypeError) as exc:
            raise LLMBadResponseError(f"Unexpected Ollama response shape: {data}") from exc

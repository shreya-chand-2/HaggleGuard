"""Groq API provider adapter (OpenAI-compatible free tier endpoint)."""

from __future__ import annotations

from backend.app.llm.base import BaseLLMClient, LLMBadResponseError, LLMError, post_json


class GroqLLMClient(BaseLLMClient):
    """Calls Groq's OpenAI-compatible chat completions endpoint with JSON mode."""

    provider_name = "groq"

    def __init__(
        self,
        model_name: str,
        api_key: str = "",
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        base_delay_seconds: float = 0.5,
    ) -> None:
        super().__init__(
            model_name=model_name,
            max_retries=max_retries,
            base_delay_seconds=base_delay_seconds,
        )
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    def _generate_raw_json(self, system_prompt: str, user_payload: str) -> str:
        if not self.api_key:
            raise LLMError("GROQ_API_KEY is not set")
        url = "https://api.groq.com/openai/v1/chat/completions"
        payload = {
            "model": self.model_name,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_payload},
            ],
        }
        data = post_json(
            url=url,
            payload=payload,
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout_seconds=self.timeout_seconds,
            redact_secrets=[self.api_key],
        )
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMBadResponseError(f"Unexpected Groq response shape: {data}") from exc

"""Google Gemini API provider adapter (free tier compatible)."""

from __future__ import annotations

from backend.app.llm.base import BaseLLMClient, LLMBadResponseError, LLMError, post_json


class GeminiLLMClient(BaseLLMClient):
    """Calls Gemini generateContent REST endpoint with JSON responseMimeType."""

    provider_name = "gemini"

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
            raise LLMError("GEMINI_API_KEY is not set")
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_payload}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        data = post_json(
            url=url,
            payload=payload,
            headers={"X-goog-api-key": self.api_key},
            timeout_seconds=self.timeout_seconds,
            redact_secrets=[self.api_key],
        )
        try:
            return str(data["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMBadResponseError(f"Unexpected Gemini response shape: {data}") from exc

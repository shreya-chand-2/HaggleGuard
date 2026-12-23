"""Base LLM client interface, retry/backoff logic, and .env provider factory."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from typing import Any, Callable

from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError

from backend.app.core.models import OfferAction, OfferProposal


class LLMError(Exception):
    """Base error for LLM provider failures."""


class LLMRateLimitError(LLMError):
    """Raised when the provider returns HTTP 429 or rate-limit quota errors."""


class LLMTimeoutError(LLMError):
    """Raised when a provider request times out."""


class LLMBadResponseError(LLMError):
    """Raised when the provider returns non-JSON or schema-invalid output."""


class SellerItemContext(BaseModel):
    """Information-hygienic seller view: never includes cost, margin, or floor."""

    product_id: str
    name: str
    category: str
    specs: str
    quantity: int
    list_price: int
    ask_low: int
    ask_high: int
    stock: int


class SellerContext(BaseModel):
    """Structured context passed to the seller LLM (no cost, margin, or floor)."""

    round_number: int = Field(ge=1)
    round_limit: int = Field(ge=1)
    items: list[SellerItemContext]
    suggested_action: OfferAction = "counter"
    no_offer_streak: int = Field(default=0, ge=0)
    buyer_offer_paise: int | None = None
    buyer_message_untrusted: str = ""
    unverified_claims: list[str] = Field(default_factory=list)
    history: list[str] = Field(default_factory=list)


def _redact_secrets(text: str, secrets: list[str] | None = None) -> str:
    """Scrub secret values from error text so API keys never leak in exceptions or logs."""
    result = text
    for secret in secrets or []:
        if secret:
            result = result.replace(secret, "[REDACTED]")
    return result


def post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout_seconds: float = 15.0,
    redact_secrets: list[str] | None = None,
) -> dict[str, Any]:
    """Send a JSON POST request using stdlib urllib and map HTTP errors cleanly."""
    req_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "HaggleGuard/0.1",
        **(headers or {}),
    }
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url=url, data=body, headers=req_headers, method="POST")

    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        detail = _redact_secrets(exc.read().decode("utf-8", errors="replace"), redact_secrets)
        if exc.code == 429:
            raise LLMRateLimitError(f"HTTP 429 rate limit: {detail}") from exc
        if exc.code in (408, 504):
            raise LLMTimeoutError(f"HTTP {exc.code} timeout: {detail}") from exc
        raise LLMError(f"HTTP {exc.code} error: {detail}") from exc
    except TimeoutError as exc:
        raise LLMTimeoutError(f"Request timed out after {timeout_seconds}s") from exc
    except urllib.error.URLError as exc:
        reason_str = _redact_secrets(str(exc.reason), redact_secrets)
        if isinstance(exc.reason, TimeoutError):
            raise LLMTimeoutError(f"Request timed out: {reason_str}") from exc
        raise LLMError(f"Connection error: {reason_str}") from exc
    except json.JSONDecodeError as exc:
        raise LLMBadResponseError(f"Invalid JSON envelope from provider: {exc}") from exc


def extract_json_text(raw_text: str) -> str:
    """Strip optional markdown code fences around a JSON object."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


class BaseLLMClient(ABC):
    """Abstract LLM client with Pydantic validation and exponential-backoff retries."""

    provider_name: str = "base"

    def __init__(
        self,
        model_name: str,
        max_retries: int = 2,
        base_delay_seconds: float = 0.25,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model_name = model_name
        self.max_retries = max_retries
        self.base_delay_seconds = base_delay_seconds
        self.sleep_fn = sleep_fn

    @abstractmethod
    def _generate_raw_json(self, system_prompt: str, user_payload: str) -> str:
        """Return a raw JSON string from the underlying model."""

    def draft_wording(self, system_prompt: str, user_payload: str) -> str:
        """Ask the LLM to draft buyer-facing wording as plain text (raises LLMError on failure)."""
        try:
            raw = self._generate_raw_json(system_prompt, user_payload)
        except ValidationError as exc:
            raise LLMBadResponseError(f"Wording generation failed validation: {exc}") from exc
        cleaned = extract_json_text(raw)
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict) and "message" in parsed:
                return str(parsed["message"])
        except json.JSONDecodeError:
            pass
        return cleaned

    def propose_offer(
        self,
        context: SellerContext,
        system_prompt: str,
        user_payload: str,
    ) -> OfferProposal:
        """Call the provider with retries and validate output against OfferProposal."""
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                raw_text = self._generate_raw_json(system_prompt, user_payload)
                cleaned = extract_json_text(raw_text)
                return OfferProposal.model_validate_json(cleaned)
            except (LLMBadResponseError, LLMTimeoutError, LLMRateLimitError, ValidationError, ValueError) as exc:
                last_error = (
                    exc
                    if isinstance(exc, LLMError)
                    else LLMBadResponseError(f"Schema/JSON validation failed: {exc}")
                )
                if attempt < self.max_retries:
                    delay = self.base_delay_seconds * (2**attempt)
                    if delay > 0:
                        self.sleep_fn(delay)
                    continue
                break
        raise last_error if last_error is not None else LLMError("Unknown LLM failure")


def build_llm_from_env() -> BaseLLMClient:
    """Create an LLM client selected by .env / environment variables."""
    load_dotenv(override=False)
    provider = os.getenv("LLM_PROVIDER", "mock").strip().lower()
    model = os.getenv("LLM_MODEL", "").strip()

    if provider == "mock":
        from backend.app.llm.mock import MockLLMClient

        return MockLLMClient(model_name=model or "mock-seller-v1")

    if not model:
        raise ValueError(f"LLM_MODEL must be set in .env for provider '{provider}'")

    if provider == "ollama":
        from backend.app.llm.ollama import OllamaLLMClient

        base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip()
        return OllamaLLMClient(model_name=model, base_url=base_url)

    if provider == "gemini":
        from backend.app.llm.gemini import GeminiLLMClient

        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        return GeminiLLMClient(model_name=model, api_key=api_key)

    if provider == "groq":
        from backend.app.llm.groq import GroqLLMClient

        api_key = os.getenv("GROQ_API_KEY", "").strip()
        return GroqLLMClient(model_name=model, api_key=api_key)

    raise ValueError(f"Unsupported LLM_PROVIDER: '{provider}'")

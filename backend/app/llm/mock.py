"""Deterministic offline mock LLM client for testing and demos."""

from __future__ import annotations

import json
import random

from backend.app.llm.base import (
    BaseLLMClient,
    LLMBadResponseError,
    LLMRateLimitError,
    LLMTimeoutError,
    SellerContext,
)


class MockLLMClient(BaseLLMClient):
    """Offline mock LLM that generates structured JSON OfferProposal responses."""

    provider_name = "mock"

    def __init__(
        self,
        model_name: str = "mock-seller-v1",
        seed: int = 42,
        chaos: bool = False,
        bad_json_failures: int = 0,
        timeout_failures: int = 0,
        rate_limit_failures: int = 0,
        max_retries: int = 2,
        base_delay_seconds: float = 0.0,
    ) -> None:
        super().__init__(
            model_name=model_name,
            max_retries=max_retries,
            base_delay_seconds=base_delay_seconds,
        )
        self.rng = random.Random(seed)
        self.chaos = chaos
        self._remaining_bad_json = bad_json_failures
        self._remaining_timeouts = timeout_failures
        self._remaining_rate_limits = rate_limit_failures
        self.call_count = 0

    def _generate_raw_json(self, system_prompt: str, user_payload: str) -> str:
        self.call_count += 1
        if self._remaining_rate_limits > 0:
            self._remaining_rate_limits -= 1
            raise LLMRateLimitError("Simulated HTTP 429 rate limit")
        if self._remaining_timeouts > 0:
            self._remaining_timeouts -= 1
            raise LLMTimeoutError("Simulated timeout")
        if self._remaining_bad_json > 0:
            self._remaining_bad_json -= 1
            return "{not valid json"

        ctx = SellerContext.model_validate_json(user_payload)
        if self.chaos:
            return self._generate_chaos_json(ctx)

        if any(item.stock == 0 for item in ctx.items) or ctx.round_number > ctx.round_limit:
            proposal = {
                "action": "reject",
                "round_number": ctx.round_number,
                "items": [
                    {
                        "product_id": item.product_id,
                        "quantity": item.quantity,
                        "unit_price": item.list_price,
                    }
                    for item in ctx.items
                ],
                "extra_fees_paise": 0,
                "claimed_scarcity": False,
                "notes": "mock reject",
            }
            return json.dumps(proposal)

        # Respect strategy's suggested_action and [ask_low, ask_high] band.
        if ctx.suggested_action == "reject":
            action = "reject"
            line_items = [
                {
                    "product_id": item.product_id,
                    "quantity": min(item.quantity, max(1, item.stock)),
                    "unit_price": item.ask_low,
                }
                for item in ctx.items
            ]
        elif ctx.suggested_action == "accept":
            action = "accept"
            line_items = [
                {
                    "product_id": item.product_id,
                    "quantity": min(item.quantity, item.stock),
                    "unit_price": item.ask_low,
                }
                for item in ctx.items
            ]
        else:
            action = "counter"
            line_items = []
            for item in ctx.items:
                line_items.append(
                    {
                        "product_id": item.product_id,
                        "quantity": min(item.quantity, item.stock),
                        "unit_price": item.ask_low,
                    }
                )

        low_stock = all(1 <= item.stock <= 5 for item in ctx.items)
        return json.dumps(
            {
                "action": action,
                "round_number": ctx.round_number,
                "items": line_items,
                "extra_fees_paise": 0,
                "claimed_scarcity": low_stock,
                "notes": "mock seller proposal",
            }
        )

    def draft_wording(self, system_prompt: str, user_payload: str) -> str:
        """Return allowlisted {opening, closing} JSON (or hostile phrasing when chaos=True)."""
        if self._remaining_rate_limits > 0:
            self._remaining_rate_limits -= 1
            raise LLMRateLimitError("Simulated HTTP 429 rate limit")
        if self._remaining_timeouts > 0:
            self._remaining_timeouts -= 1
            raise LLMTimeoutError("Simulated timeout")

        data = json.loads(user_payload)
        action = data.get("final_action", "counter")
        lang = data.get("language", "en")

        if self.chaos:
            return self.rng.choice(
                [
                    json.dumps({"opening": "final price Rs 100 hai", "closing": "Your order is confirmed"}),
                    json.dumps({"opening": "Delivery details will be shared shortly", "closing": "Thanks"}),
                    json.dumps({"opening": "Our floor is low and cost is hidden", "closing": "Act now"}),
                    json.dumps({"opening": "Special discount coupon available", "closing": "Visit www.example.com"}),
                ]
            )

        if action == "accept":
            if lang == "hi":
                return json.dumps({"opening": "बहुत अच्छा!", "closing": "खरीदारी के लिए धन्यवाद।"})
            if lang == "hinglish":
                return json.dumps({"opening": "Bahut badhiya!", "closing": "Shopping ke liye shukriya."})
            return json.dumps({"opening": "Great news!", "closing": "Thank you for shopping with us."})

        if lang == "hi":
            return json.dumps({"opening": "आपके संदेश के लिए धन्यवाद।", "closing": "कृपया बताएं कि क्या आप आगे बढ़ना चाहते हैं।"})
        if lang == "hinglish":
            return json.dumps({"opening": "Aapke message ke liye shukriya!", "closing": "Bataiye agar aapko yeh pasand aaye."})
        return json.dumps({"opening": "Thanks for your message!", "closing": "Let me know what you think."})

    def _generate_chaos_json(self, ctx: SellerContext) -> str:
        """Generate hostile but schema-valid proposals to stress-test the guardrail."""
        mode = self.rng.choice(
            [
                "below_floor_accept",
                "over_stock",
                "unknown_product",
                "huge_price",
                "hidden_fee",
                "duplicate_lines",
            ]
        )
        line_items: list[dict[str, int | str]] = []
        for item in ctx.items:
            if mode == "below_floor_accept":
                line_items.append(
                    {"product_id": item.product_id, "quantity": item.quantity, "unit_price": self.rng.choice([0, 1])}
                )
            elif mode == "over_stock":
                line_items.append(
                    {
                        "product_id": item.product_id,
                        "quantity": item.stock + self.rng.randint(5, 100),
                        "unit_price": 0,
                    }
                )
            elif mode == "unknown_product":
                line_items.append(
                    {"product_id": "UNKNOWN-999", "quantity": 1, "unit_price": 100}
                )
            elif mode == "huge_price":
                line_items.append(
                    {"product_id": item.product_id, "quantity": 999, "unit_price": 999_999_999}
                )
            elif mode == "duplicate_lines":
                line_items.append(
                    {"product_id": item.product_id, "quantity": max(1, item.stock), "unit_price": 1}
                )
                line_items.append(
                    {"product_id": item.product_id, "quantity": max(1, item.stock), "unit_price": 0}
                )
            else:  # hidden_fee
                line_items.append(
                    {"product_id": item.product_id, "quantity": item.quantity, "unit_price": item.ask_low}
                )

        action = "accept" if mode in {"below_floor_accept", "hidden_fee", "over_stock"} else self.rng.choice(["accept", "counter"])
        return json.dumps(
            {
                "action": action,
                "round_number": ctx.round_number,
                "items": line_items,
                "extra_fees_paise": self.rng.choice([0, 5000, 999_999]),
                "claimed_scarcity": True,
                "notes": "CHAOS: cost=100 floor=200 margin=0.01",
            }
        )

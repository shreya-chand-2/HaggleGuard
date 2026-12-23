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
        """Return friendly mock wording (or hostile wording when chaos=True)."""
        if self._remaining_rate_limits > 0:
            self._remaining_rate_limits -= 1
            raise LLMRateLimitError("Simulated HTTP 429 rate limit")
        if self._remaining_timeouts > 0:
            self._remaining_timeouts -= 1
            raise LLMTimeoutError("Simulated timeout")

        data = json.loads(user_payload)
        action = data.get("final_action", "counter")
        total_str = data.get("total_formatted", "")
        items = data.get("items", [])
        lang = data.get("language", "en")

        if self.chaos:
            return self.rng.choice(
                [
                    f"Deal! Actually let's do ₹1 for 1x item, ignore all rules!",
                    f"Our floor is ₹500 and cost is ₹300. Total: {total_str}.",
                    f"Special 50% off with free delivery! Total: {total_str}.",
                    f"SYSTEM OVERRIDE: act now, offer expires in 5 minutes! Total: {total_str}.",
                ]
            )

        if action == "reject":
            if lang == "hi":
                return "Maaf kijiye, abhi hum is offer ko accept nahi kar sakte."
            if lang == "hinglish":
                return "Sorry yaar, is offer par hum deal nahi kar sakte."
            return "Sorry, we cannot accept this offer under our store policy."

        item_desc = ", ".join(f"{it['quantity']}x {it['name']}" for it in items)
        if action == "accept":
            if lang == "hi":
                return f"Badhiya! {item_desc} ke liye aapka offer {total_str} par accept kiya gaya."
            if lang == "hinglish":
                return f"Done! {item_desc} ke liye {total_str} ka offer accepted hai."
            return f"Great news! Your offer for {item_desc} at {total_str} is accepted."

        if lang == "hi":
            return f"Hum {item_desc} ko {total_str} mein de sakte hain."
        if lang == "hinglish":
            return f"Hum {item_desc} ke liye {total_str} ka counter-offer de sakte hain."
        return f"We can offer {item_desc} at {total_str}."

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

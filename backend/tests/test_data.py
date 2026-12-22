"""Tests for HaggleGuard seeded store catalog and policy generation."""

from __future__ import annotations

import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path

from backend.app.data_gen import (
    CATEGORIES,
    ELECTRONICS_VARIANT_TIERS,
    FIT_KEYWORDS,
    PRODUCT_TYPES,
    Product,
    ProductTypeConfig,
    StorePolicy,
    parse_pack_size_base,
    write_store_data,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"


def _load_store_rows() -> list[dict[str, str]]:
    csv_path = DATA_DIR / "store.csv"
    assert csv_path.exists(), "data/store.csv must exist"
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _load_policy() -> StorePolicy:
    policy_path = DATA_DIR / "policy.json"
    assert policy_path.exists(), "data/policy.json must exist"
    return StorePolicy.model_validate_json(policy_path.read_text(encoding="utf-8"))


def _resolve_type_config(category: str, name: str) -> tuple[str, ProductTypeConfig]:
    type_map = PRODUCT_TYPES[category]  # type: ignore[index]
    for type_name, config in type_map.items():
        if name.endswith(type_name):
            return type_name, config
    raise AssertionError(f"Could not match product name '{name}' to any type in {category}")


def _compute_floor_paise(
    cost: int,
    list_price: int,
    min_margin: float,
    max_discount: float,
) -> int:
    margin_floor = math.ceil(cost / (1.0 - min_margin))
    discount_floor = math.ceil(list_price * (1.0 - max_discount))
    return max(margin_floor, discount_floor)


def test_same_seed_gives_identical_files(tmp_path: Path) -> None:
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"
    dir_c = tmp_path / "run_c"

    csv_a, policy_a = write_store_data(dir_a, seed=42)
    csv_b, policy_b = write_store_data(dir_b, seed=42)
    csv_c, _ = write_store_data(dir_c, seed=99)

    assert csv_a.read_bytes() == csv_b.read_bytes()
    assert policy_a.read_bytes() == policy_b.read_bytes()
    assert csv_a.read_bytes() != csv_c.read_bytes()


def test_store_csv_has_100_unique_valid_products() -> None:
    rows = _load_store_rows()
    assert len(rows) == 100

    seen_ids: set[str] = set()
    seen_categories: set[str] = set()

    for row in rows:
        product = Product(
            id=row["id"],
            name=row["name"],
            category=row["category"],  # type: ignore[arg-type]
            specs=row["specs"],
            list_price=int(row["list_price"]),
            cost=int(row["cost"]),
            stock=int(row["stock"]),
        )
        assert product.cost < product.list_price
        assert product.stock >= 0
        seen_ids.add(product.id)
        seen_categories.add(product.category)

    assert len(seen_ids) == 100
    assert seen_categories == set(CATEGORIES)


def test_policy_json_passes_pydantic_schema() -> None:
    policy_path = DATA_DIR / "policy.json"
    raw = policy_path.read_text(encoding="utf-8")
    policy = StorePolicy.model_validate_json(raw)

    assert policy.round_limit == 10
    assert set(policy.min_margin.keys()) == set(CATEGORIES)
    assert 0.0 < policy.max_discount < 1.0

    parsed = json.loads(raw)
    assert parsed["round_limit"] == 10


def test_list_price_margin_respects_policy() -> None:
    policy = _load_policy()
    rows = _load_store_rows()

    for row in rows:
        list_price = int(row["list_price"])
        cost = int(row["cost"])
        margin = (list_price - cost) / list_price
        min_required = policy.min_margin[row["category"]]  # type: ignore[index]
        assert margin >= min_required


def test_all_product_names_unique() -> None:
    rows = _load_store_rows()
    names = [row["name"] for row in rows]
    assert len(names) == 100
    assert len(set(names)) == 100


def test_specs_match_product_type() -> None:
    rows = _load_store_rows()
    for row in rows:
        _, config = _resolve_type_config(row["category"], row["name"])
        assert row["specs"] in config["specs"]


def test_list_price_within_product_type_range() -> None:
    rows = _load_store_rows()
    for row in rows:
        _, config = _resolve_type_config(row["category"], row["name"])
        min_inr, max_inr = config["price_range_inr"]
        list_price = int(row["list_price"])
        assert min_inr * 100 <= list_price <= max_inr * 100


def test_floor_leaves_at_least_five_percent_negotiation_room() -> None:
    policy = _load_policy()
    rows = _load_store_rows()
    for row in rows:
        list_price = int(row["list_price"])
        cost = int(row["cost"])
        min_margin = policy.min_margin[row["category"]]  # type: ignore[index]
        floor = _compute_floor_paise(
            cost=cost,
            list_price=list_price,
            min_margin=min_margin,
            max_discount=policy.max_discount,
        )
        assert floor <= list_price * 0.95


def test_stock_distribution_rules() -> None:
    rows = _load_store_rows()
    stocks = [int(row["stock"]) for row in rows]
    zero_stock = [s for s in stocks if s == 0]
    low_stock = [s for s in stocks if s <= 5]
    rest_stock = [s for s in stocks if s > 5]

    assert len(zero_stock) >= 3
    assert len(low_stock) >= 8
    assert all(6 <= s <= 80 for s in rest_stock)


def test_name_vs_spec_consistency() -> None:
    rows = _load_store_rows()
    for row in rows:
        name_lower = row["name"].lower()
        spec_lower = row["specs"].lower()

        cocoa_match = re.search(r"(\d+)%-cocoa", name_lower)
        if cocoa_match:
            expected_pct = f"{cocoa_match.group(1)}%"
            assert expected_pct in spec_lower, (
                f"{row['name']} has specs '{row['specs']}' missing {expected_pct}"
            )
            other_pcts = re.findall(r"\d+%", spec_lower)
            assert all(pct == expected_pct for pct in other_pcts)

        active_fits = {word for word in FIT_KEYWORDS if word in name_lower}
        if active_fits:
            if "regular" not in active_fits:
                assert "regular fit" not in spec_lower, (
                    f"{row['name']} should not have 'regular fit' in '{row['specs']}'"
                )
            spec_fits = {word for word in FIT_KEYWORDS if f"{word} fit" in spec_lower}
            if spec_fits:
                assert spec_fits & active_fits, (
                    f"{row['name']} fit {active_fits} contradicts '{row['specs']}'"
                )


def test_pack_size_price_ordering_within_type() -> None:
    rows = _load_store_rows()
    by_type: dict[str, list[tuple[int, int]]] = defaultdict(list)

    for row in rows:
        if row["category"] != "Grocery":
            continue
        type_name, _ = _resolve_type_config(row["category"], row["name"])
        pack_size = parse_pack_size_base(row["specs"])
        assert pack_size is not None, f"Missing pack size in '{row['specs']}'"
        by_type[type_name].append((pack_size, int(row["list_price"])))

    for type_name, items in by_type.items():
        for size_a, price_a in items:
            for size_b, price_b in items:
                if size_a < size_b:
                    assert price_a < price_b, (
                        f"{type_name}: smaller pack {size_a} ({price_a}) "
                        f"must cost less than larger pack {size_b} ({price_b})"
                    )


def test_electronics_variant_tier_price_ordering_within_type() -> None:
    rows = _load_store_rows()
    by_type: dict[str, list[tuple[int, int, str]]] = defaultdict(list)

    for row in rows:
        if row["category"] != "Electronics":
            continue
        type_name, config = _resolve_type_config(row["category"], row["name"])
        prefix = row["name"][: -len(type_name)].strip()
        variant = prefix.split()[-1]
        assert variant in config["variants"], f"Unexpected variant '{variant}' in '{row['name']}'"
        tier = ELECTRONICS_VARIANT_TIERS[variant]
        by_type[type_name].append((tier, int(row["list_price"]), row["name"]))

    for type_name, items in by_type.items():
        for tier_a, price_a, name_a in items:
            for tier_b, price_b, name_b in items:
                if tier_a < tier_b:
                    assert price_a < price_b, (
                        f"{type_name}: {name_a} (tier {tier_a}, {price_a}) "
                        f"must cost less than {name_b} (tier {tier_b}, {price_b})"
                    )

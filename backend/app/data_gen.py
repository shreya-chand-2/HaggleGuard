"""Seeded catalog and store policy generator for HaggleGuard.

All monetary values (list_price, cost) are stored as integer paise (1 INR = 100 paise).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from pathlib import Path
from typing import Literal, TypedDict

from pydantic import BaseModel, Field, field_validator, model_validator

Category = Literal["Electronics", "Fashion", "Grocery"]
CATEGORIES: tuple[Category, ...] = ("Electronics", "Fashion", "Grocery")

# Electronics variant tiers: Lite < Core/Compact < Pro/Sport < Max/Ultra
ELECTRONICS_VARIANT_TIERS: dict[str, int] = {
    # Tier 0: Entry
    "Lite": 0,
    "Mini": 0,
    "Slim": 0,
    "Glow": 0,
    "6-in-1": 0,
    "10000mAh": 0,
    "500GB": 0,
    "65%": 0,
    "HD": 0,
    # Tier 1: Standard
    "Core": 1,
    "Compact": 1,
    "Classic": 1,
    "Task": 1,
    "Arc": 1,
    "Go": 1,
    "Clear": 1,
    "7-in-1": 1,
    "TKL": 1,
    "Fit": 1,
    "1TB": 1,
    "Touch": 1,
    # Tier 2: Performance
    "Pro": 2,
    "Sport": 2,
    "Active": 2,
    "Studio": 2,
    "Stream": 2,
    "8-in-1": 2,
    "Travel": 2,
    "20000mAh": 2,
    "Boost": 2,
    "Bass": 2,
    "Outdoor": 2,
    "Wireless": 2,
    "Full": 2,
    # Tier 3: Flagship
    "Max": 3,
    "Ultra": 3,
    "Apex": 3,
    "Stealth": 3,
    "360": 3,
    "2TB": 3,
    "Rugged": 3,
    "Silent": 3,
}

FIT_KEYWORDS: tuple[str, ...] = ("oversized", "slim", "relaxed", "tailored", "tapered", "regular")
PACK_SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b", re.IGNORECASE)


class ProductTypeConfig(TypedDict):
    brands: tuple[str, ...]
    variants: tuple[str, ...]
    specs: tuple[str, ...]
    price_range_inr: tuple[int, int]


PRODUCT_TYPES: dict[Category, dict[str, ProductTypeConfig]] = {
    "Electronics": {
        "Gaming Mouse": {
            "brands": ("Voltix", "Kinetix", "Nexa", "HyperEdge"),
            "variants": ("Lite", "Core", "Pro", "Ultra", "Apex", "Stealth"),
            "specs": (
                "16000 DPI optical sensor, braided USB cable",
                "Lightweight 65g shell, programmable buttons",
                "RGB lighting, 1000Hz polling rate, 1-year warranty",
                "Ergonomic grip, PTFE feet, 2-year warranty",
            ),
            "price_range_inr": (799, 3999),
        },
        "Webcam": {
            "brands": ("Aether", "Nexa", "Pulse", "OptiView"),
            "variants": ("HD", "Compact", "Clear", "Stream", "Studio", "Pro"),
            "specs": (
                "1080p 60fps, built-in dual noise-canceling mic",
                "2K QHD autofocus, privacy shutter, USB-A/C",
                "Low-light correction, universal monitor clip",
                "Wide-angle 90-degree lens, plug-and-play USB",
            ),
            "price_range_inr": (1499, 6999),
        },
        "Desk Lamp": {
            "brands": ("Luma", "Aether", "NordicLite", "Voltix"),
            "variants": ("Glow", "Slim", "Arc", "Task", "Touch", "Studio"),
            "specs": (
                "3 color temperatures, stepless dimming, USB-C powered",
                "Eye-care flicker-free LED, flexible gooseneck",
                "Aluminum arm, timer mode, 1-year warranty",
                "Clamp mount, high CRI 95+ reading light",
            ),
            "price_range_inr": (699, 3499),
        },
        "USB-C Hub": {
            "brands": ("Voltix", "Nexa", "PortLink", "Aether"),
            "variants": ("6-in-1", "Slim", "7-in-1", "8-in-1", "Travel", "Pro"),
            "specs": (
                "4K HDMI output, 100W PD pass-through, aluminum body",
                "3x USB 3.0 ports, SD/TF card reader, braided cable",
                "Gigabit Ethernet, 5Gbps data transfer, 1-year warranty",
                "Dual-display support, compact pocket design",
            ),
            "price_range_inr": (999, 4999),
        },
        "Power Bank": {
            "brands": ("Voltix", "Pulse", "ChargeMax", "Kinetix"),
            "variants": ("10000mAh", "Slim", "Compact", "20000mAh", "Boost", "Pro"),
            "specs": (
                "22.5W fast charge, dual USB-C/USB-A ports",
                "PD 30W fast charge, LED battery percentage display",
                "Airline-safe Li-Polymer cell, 1-year warranty",
                "Pass-through charging, multi-protect safety chip",
            ),
            "price_range_inr": (999, 4499),
        },
        "Bluetooth Speaker": {
            "brands": ("Pulse", "SoundCraft", "Aether", "BoomBox"),
            "variants": ("Mini", "Go", "Bass", "Outdoor", "Studio", "360"),
            "specs": (
                "Bluetooth 5.3, IPX5 water resistant, 12-hour playtime",
                "20W stereo sound, fast charge via USB-C",
                "Deep bass radiator, Bluetooth 5.3, built-in mic",
                "IPX5 splashproof, TWS pairing, 1-year warranty",
            ),
            "price_range_inr": (1499, 9999),
        },
        "Smartwatch": {
            "brands": ("Pulse", "Kinetix", "ChronoFit", "Nexa"),
            "variants": ("Lite", "Fit", "Classic", "Active", "Sport", "Pro"),
            "specs": (
                "AMOLED display, Bluetooth calling, IPX5 water resistant",
                "Heart-rate & SpO2 tracking, 7-day battery, fast charge",
                "Built-in GPS, 100+ sports modes, 1-year warranty",
                "Bluetooth 5.3, IPX5 rated, interchangeable strap",
            ),
            "price_range_inr": (1999, 14999),
        },
        "Portable SSD": {
            "brands": ("Nexa", "DataVault", "Voltix", "Aether"),
            "variants": ("500GB", "Slim", "1TB", "Pro", "2TB", "Rugged"),
            "specs": (
                "1050MB/s read speed, USB 3.2 Gen 2 Type-C",
                "Shock-resistant aluminum enclosure, 3-year warranty",
                "Hardware AES-256 encryption, USB-C & USB-A cables",
                "Pocket-sized NVMe storage, plug-and-play",
            ),
            "price_range_inr": (4499, 12999),
        },
        "Mechanical Keyboard": {
            "brands": ("Kinetix", "KeyForge", "Voltix", "HyperEdge"),
            "variants": ("65%", "TKL", "Wireless", "Full", "Pro", "Silent"),
            "specs": (
                "Hot-swappable tactile switches, PBT keycaps",
                "Per-key RGB backlight, detachable USB-C cable",
                "Gasket-mounted aluminum frame, N-key rollover",
                "75% compact layout, 2-year warranty",
            ),
            "price_range_inr": (1999, 9999),
        },
    },
    "Fashion": {
        "Linen Shirt": {
            "brands": ("LoomCraft", "Kora", "ThreadLine", "Verve"),
            "variants": ("Classic", "Relaxed", "Tailored", "Breeze", "Resort", "Everyday"),
            "specs": (
                "100% pure flax linen, breathable summer weave",
                "Regular fit, mother-of-pearl buttons, machine wash",
                "Relaxed fit, mandarin collar, pre-washed soft finish",
                "Tailored fit, lightweight weave, reinforced side seams",
            ),
            "price_range_inr": (999, 2999),
        },
        "Polo Shirt": {
            "brands": ("ThreadLine", "NorthWear", "Verve", "LoomCraft"),
            "variants": ("Classic", "Pique", "Slim", "Sport", "Heritage", "Everyday"),
            "specs": (
                "100% combed cotton pique, 2-button placket",
                "Breathable knit, ribbed collar and cuffs",
                "Moisture-wicking cotton blend, regular fit",
                "Slim fit, pre-shrunk fabric, machine washable",
            ),
            "price_range_inr": (699, 2499),
        },
        "Cotton T-Shirt": {
            "brands": ("LoomCraft", "ThreadLine", "Kora", "NorthWear"),
            "variants": ("Essential", "Crew", "Relaxed", "Heavyweight", "Daily", "Vintage"),
            "specs": (
                "100% organic cotton, 180 GSM jersey knit",
                "Tagless crew neck, pre-shrunk, machine wash",
                "Bio-washed soft finish, regular fit",
                "Relaxed fit, breathable combed cotton, reinforced shoulder tape",
            ),
            "price_range_inr": (399, 1499),
        },
        "Chino Trousers": {
            "brands": ("NorthWear", "ThreadLine", "Verve", "LoomCraft"),
            "variants": ("Slim", "Tailored", "Stretch", "Classic", "Urban", "Tapered"),
            "specs": (
                "98% cotton 2% elastane, comfortable 4-way stretch",
                "Tapered fit, zip fly, reinforced belt loops",
                "Slim fit twill weave, wrinkle-resistant finish",
                "Tailored fit, mid-rise 4-pocket everyday styling",
            ),
            "price_range_inr": (1199, 3499),
        },
        "Denim Jacket": {
            "brands": ("NorthWear", "Verve", "ThreadLine", "Kora"),
            "variants": ("Vintage", "Trucker", "Selvedge", "Classic", "Washed", "Urban"),
            "specs": (
                "12 oz rigid cotton denim, metal shank buttons",
                "Twin chest flap pockets, reinforced topstitching",
                "Stone-washed finish, adjustable waist tabs",
                "All-season layering fit, 100% cotton",
            ),
            "price_range_inr": (1999, 5999),
        },
        "Hooded Sweatshirt": {
            "brands": ("NorthWear", "LoomCraft", "Verve", "ThreadLine"),
            "variants": ("Fleece", "Oversized", "Pullover", "Zip", "Essential", "Street"),
            "specs": (
                "320 GSM brushed cotton fleece, kangaroo pocket",
                "Double-lined hood with drawstring, ribbed cuffs",
                "Soft interior fleece, pre-shrunk regular fit",
                "Oversized relaxed fit, heavyweight cotton-poly blend",
            ),
            "price_range_inr": (999, 3499),
        },
        "Leather Belt": {
            "brands": ("HideCraft", "Verve", "NorthWear", "Kora"),
            "variants": ("Reversible", "Formal", "Casual", "Braided", "Classic", "Heritage"),
            "specs": (
                "Full-grain vegetable-tanned leather, brass buckle",
                "35mm strap width, 5-hole adjustable sizing",
                "Reversible black/brown finish, zinc-alloy buckle",
                "Hand-stitched edges, durable everyday wear",
            ),
            "price_range_inr": (499, 2499),
        },
        "Wool Scarf": {
            "brands": ("Kora", "LoomCraft", "NorthWear", "Verve"),
            "variants": ("Merino", "Plaid", "Knit", "Cashmere-Blend", "Winter", "Classic"),
            "specs": (
                "100% fine merino wool, soft fringed edges",
                "200cm x 35cm wrap size, dry clean recommended",
                "Lightweight thermal knit, itch-free finish",
                "Herringbone weave, warm winter essential",
            ),
            "price_range_inr": (599, 2499),
        },
        "Running Sneakers": {
            "brands": ("StrideX", "Verve", "NorthWear", "Kinetix"),
            "variants": ("Velocity", "Aero", "Glide", "Trail", "Pace", "Cloud"),
            "specs": (
                "Breathable engineered mesh upper, EVA cushioned sole",
                "High-traction rubber outsole, heel support counter",
                "Lightweight 240g build, removable memory-foam insole",
                "Shock-absorbing midsole, lace-up athletic fit",
            ),
            "price_range_inr": (1999, 7999),
        },
        "Canvas Backpack": {
            "brands": ("NorthWear", "LoomCraft", "TrailPack", "Verve"),
            "variants": ("Commuter", "Daypack", "Roll-Top", "Campus", "Urban", "Vintage"),
            "specs": (
                "Water-repellent waxed canvas, 15.6-inch laptop sleeve",
                "22L capacity, padded ergonomic shoulder straps",
                "Heavy-duty YKK zippers, dual side bottle pockets",
                "Reinforced base panel, hidden anti-theft pocket",
            ),
            "price_range_inr": (799, 3499),
        },
    },
    "Grocery": {
        "Basmati Rice": {
            "brands": ("HarvestRoot", "PureVale", "RoyalGrain", "EarthBarn"),
            "variants": ("Aged", "Organic", "Extra-Long", "Traditional", "Classic", "Gold"),
            "specs": (
                "1kg resealable pouch, 24-month aged long grain",
                "1kg pack, naturally aged Himalayan foothills crop",
                "2kg pack, unpolished pesticide-free harvest",
                "5kg family pack, aromatic non-sticky grains",
            ),
            "price_range_inr": (90, 450),
        },
        "Roasted Peanut Butter": {
            "brands": ("PureVale", "NutriMill", "HarvestRoot", "SunOrchard"),
            "variants": ("Crunchy", "Creamy", "Unsweetened", "Classic", "High-Protein", "Honey"),
            "specs": (
                "340g glass jar, 100% roasted peanuts, no palm oil",
                "400g jar, no hydrogenated oils or preservatives",
                "500g jar, high protein 30g/100g, zero added sugar",
                "1kg value tub, slow-roasted crunchy texture",
            ),
            "price_range_inr": (149, 499),
        },
        "Rolled Oats": {
            "brands": ("GreenMill", "HarvestRoot", "PureVale", "EarthBarn"),
            "variants": ("Organic", "Wholegrain", "Jumbo", "High-Fiber", "Classic", "Quick"),
            "specs": (
                "500g resealable pouch, 100% wholegrain rolled oats",
                "750g jar, gluten-free certified whole oats",
                "1kg value pack, high dietary fiber, no added sugar",
                "1kg pouch, slow-kilned creamy breakfast oats",
            ),
            "price_range_inr": (99, 399),
        },
        "Chia Seeds": {
            "brands": ("GreenMill", "EarthBarn", "SunOrchard", "PureVale"),
            "variants": ("Organic", "Raw", "Black", "Superfood", "Sprouted", "Pure"),
            "specs": (
                "200g pouch, vegan plant-protein source",
                "250g zip-lock pouch, rich in Omega-3 & fiber",
                "400g jar, triple-cleaned, no preservatives",
                "500g pack, raw unroasted black chia seeds",
            ),
            "price_range_inr": (149, 599),
        },
        "Almond Butter": {
            "brands": ("SunOrchard", "PureVale", "NutriMill", "EarthBarn"),
            "variants": ("Creamy", "Crunchy", "Roasted", "Unsweetened", "Stone-Ground", "Organic"),
            "specs": (
                "200g glass jar, 100% California almonds, no added oil",
                "250g jar, lightly roasted, preservative-free",
                "300g jar, stone-ground, zero refined sugar",
                "350g jar, keto-friendly plant protein spread",
            ),
            "price_range_inr": (299, 899),
        },
        "Arabica Coffee Beans": {
            "brands": ("RoastCraft", "HarvestRoot", "PureVale", "MountainBrew"),
            "variants": ("Medium-Roast", "Dark-Roast", "Single-Origin", "Espresso", "Estate", "Whole"),
            "specs": (
                "250g valve-sealed bag, 100% Chikmagalur Arabica",
                "250g tin, medium roast for pour-over & French press",
                "500g pack, freshly roasted whole beans, chocolate notes",
                "500g bag, single-estate shade-grown Arabica",
            ),
            "price_range_inr": (349, 1299),
        },
        "Extra Virgin Olive Oil": {
            "brands": ("SunOrchard", "PureVale", "OliveGrove", "EarthBarn"),
            "variants": ("Cold-Pressed", "Mediterranean", "Organic", "First-Press", "Reserve", "Pure"),
            "specs": (
                "250ml tin, single-estate cold press olive oil",
                "500ml dark glass bottle, first cold press, acidity <0.4%",
                "750ml glass bottle, rich polyphenols, cold-extracted",
                "1L bottle, unrefined cold press for salads & dips",
            ),
            "price_range_inr": (499, 1999),
        },
        "Raw Forest Honey": {
            "brands": ("EarthBarn", "HarvestRoot", "SunOrchard", "PureVale"),
            "variants": ("Wildflower", "Multiflora", "Unprocessed", "Himalayan", "Organic", "Pure"),
            "specs": (
                "250g glass jar, NMR-tested pure raw honey",
                "350g squeeze bottle, zero added sugar or syrup",
                "500g jar, unheated & unfiltered forest nectar",
                "500g glass jar, ethically harvested wildflower honey",
            ),
            "price_range_inr": (199, 799),
        },
        "Green Tea Leaves": {
            "brands": ("GreenMill", "PureVale", "HarvestRoot", "LeafCraft"),
            "variants": ("Loose-Leaf", "Himalayan", "Jasmine", "Mint", "Organic", "Whole-Leaf"),
            "specs": (
                "100g airtight tin, whole-leaf Darjeeling green tea",
                "100g box, hand-plucked first-flush green tea",
                "150g zip pouch, antioxidant-rich loose tea leaves",
                "200g pack, sun-dried whole leaves, 80+ cups",
            ),
            "price_range_inr": (149, 599),
        },
        "Dark Chocolate Bar": {
            "brands": ("CacaoPure", "EarthBarn", "SunOrchard", "PureVale"),
            "variants": ("70%-Cocoa", "85%-Cocoa", "Sea-Salt", "Roasted-Almond", "Single-Origin", "Intense"),
            "specs": (
                "80g bar, 70% stone-ground cacao nibs, low sugar",
                "90g foil-wrapped bar, 70% rich antioxidant cacao",
                "100g bar, 70% single-origin cocoa, vegan & soy-free",
                "100g bar, 85% intense dark chocolate, zero palm oil",
            ),
            "price_range_inr": (99, 499),
        },
    },
}


class Product(BaseModel):
    """Schema for a single store catalog item."""

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: Category
    specs: str = Field(min_length=1)
    list_price: int = Field(gt=0, description="List price in integer paise")
    cost: int = Field(gt=0, description="Unit cost in integer paise")
    stock: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_cost_below_list_price(self) -> Product:
        if self.cost >= self.list_price:
            raise ValueError(
                f"cost ({self.cost}) must be strictly less than list_price ({self.list_price})"
            )
        return self


class StorePolicy(BaseModel):
    """Schema for deterministic store negotiation guardrails."""

    min_margin: dict[Category, float]
    max_discount: float = Field(gt=0.0, lt=1.0)
    round_limit: int = Field(default=10, ge=1)

    @field_validator("min_margin")
    @classmethod
    def validate_min_margin(cls, value: dict[Category, float]) -> dict[Category, float]:
        missing = set(CATEGORIES) - set(value.keys())
        if missing:
            raise ValueError(f"min_margin missing categories: {sorted(missing)}")
        for cat, margin in value.items():
            if not (0.0 < margin < 1.0):
                raise ValueError(f"min_margin for {cat} must be between 0 and 1, got {margin}")
        return value


def build_default_policy() -> StorePolicy:
    """Return the default store negotiation policy."""
    return StorePolicy(
        min_margin={
            "Electronics": 0.15,
            "Fashion": 0.25,
            "Grocery": 0.10,
        },
        max_discount=0.30,
        round_limit=10,
    )


def parse_pack_size_base(spec: str) -> int | None:
    """Parse pack size from spec string into grams or milliliters."""
    match = PACK_SIZE_RE.search(spec)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).lower()
    if unit in ("kg", "l"):
        return int(round(amount * 1000))
    return int(round(amount))


def _filter_compatible_specs(variant: str, specs: tuple[str, ...]) -> tuple[str, ...]:
    """Return specs that do not contradict claims in the variant name."""
    variant_lower = variant.lower()

    # Cocoa percentage consistency for chocolate bars.
    cocoa_match = re.search(r"(\d+)%-cocoa", variant_lower)
    if cocoa_match:
        pct = f"{cocoa_match.group(1)}%"
        matched = tuple(s for s in specs if pct in s)
        if matched:
            return matched

    # Fit consistency for apparel.
    active_fits = {word for word in FIT_KEYWORDS if word in variant_lower}
    if active_fits:
        compatible: list[str] = []
        for spec in specs:
            spec_lower = spec.lower()
            spec_fits = {word for word in FIT_KEYWORDS if f"{word} fit" in spec_lower}
            if not spec_fits or spec_fits & active_fits:
                # Never allow "regular fit" on Oversized/Slim/Relaxed/Tailored/Tapered items.
                if "regular fit" in spec_lower and "regular" not in active_fits:
                    continue
                compatible.append(spec)
        if compatible:
            return tuple(compatible)

    return specs


def _price_band_for_rank(min_inr: int, max_inr: int, rank: int, total_ranks: int) -> tuple[int, int]:
    """Partition [min_inr, max_inr] into non-overlapping ordered bands."""
    if total_ranks <= 1:
        return min_inr, max_inr
    step = (max_inr - min_inr) / total_ranks
    band_low = min_inr + int(rank * step) + (1 if rank > 0 else 0)
    band_high = max_inr if rank == total_ranks - 1 else min_inr + int((rank + 1) * step)
    return band_low, max(band_low, band_high)


def _select_list_price_inr(
    rng: random.Random,
    category: Category,
    variant: str,
    spec: str,
    config: ProductTypeConfig,
) -> int:
    """Select list_price in INR respecting Electronics variant tiers and Grocery pack sizes."""
    min_inr, max_inr = config["price_range_inr"]

    if category == "Electronics":
        tiers = sorted({ELECTRONICS_VARIANT_TIERS[v] for v in config["variants"]})
        tier = ELECTRONICS_VARIANT_TIERS[variant]
        rank = tiers.index(tier)
        band_low, band_high = _price_band_for_rank(min_inr, max_inr, rank, len(tiers))
        return rng.randint(band_low, band_high)

    if category == "Grocery":
        pack_sizes = sorted(
            {size for s in config["specs"] if (size := parse_pack_size_base(s)) is not None}
        )
        current_size = parse_pack_size_base(spec)
        if current_size is not None and len(pack_sizes) > 1:
            rank = pack_sizes.index(current_size)
            band_low, band_high = _price_band_for_rank(min_inr, max_inr, rank, len(pack_sizes))
            return rng.randint(band_low, band_high)

    return rng.randint(min_inr, max_inr)


def _build_stock_schedule(rng: random.Random, count: int) -> list[int]:
    """Build deterministic stock levels: >=3 at 0, >=8 at <=5, rest 6..80."""
    if count < 10:
        return [rng.randint(0, 80) for _ in range(count)]

    zero_count = 4
    low_stock_count = 6  # total <= 5 is 10 (>= 8)
    rest_count = count - zero_count - low_stock_count

    stocks = (
        [0] * zero_count
        + [rng.randint(1, 5) for _ in range(low_stock_count)]
        + [rng.randint(6, 80) for _ in range(rest_count)]
    )
    rng.shuffle(stocks)
    return stocks


def generate_products(seed: int = 42, count: int = 100) -> list[Product]:
    """Generate a deterministic list of realistic, uniquely named products."""
    rng = random.Random(seed)
    policy = build_default_policy()
    stocks = _build_stock_schedule(rng, count)

    used_names: set[str] = set()
    products: list[Product] = []

    for idx in range(count):
        category = CATEGORIES[idx % len(CATEGORIES)]
        type_map = PRODUCT_TYPES[category]
        type_names = tuple(type_map.keys())
        type_name = type_names[(idx // len(CATEGORIES)) % len(type_names)]
        config = type_map[type_name]

        # Pick a unique product name for this type.
        name = ""
        variant = ""
        for attempt in range(50):
            brand = rng.choice(config["brands"])
            variant = rng.choice(config["variants"])
            candidate = f"{brand} {variant} {type_name}"
            if attempt > 20:
                candidate = f"{brand} {variant} S{attempt} {type_name}"
            if candidate not in used_names:
                name = candidate
                used_names.add(name)
                break
        if not name:
            variant = config["variants"][0]
            name = f"{config['brands'][0]} {variant} Edition-{idx + 1} {type_name}"
            used_names.add(name)

        compatible_specs = _filter_compatible_specs(variant, config["specs"])
        spec = rng.choice(compatible_specs)

        list_price_inr = _select_list_price_inr(
            rng=rng,
            category=category,
            variant=variant,
            spec=spec,
            config=config,
        )
        list_price = list_price_inr * 100

        # Cost is 55-85% of list_price, capped so floor <= 0.95 * list_price.
        min_margin = policy.min_margin[category]
        max_cost_ratio = min(0.85, 0.94 * (1.0 - min_margin))
        cost_ratio = rng.uniform(0.55, max_cost_ratio)
        cost = int(round(list_price * cost_ratio))
        cost = max(1, min(cost, list_price - 1))

        product_id = f"{category[:4].upper()}-{idx + 1:03d}"

        products.append(
            Product(
                id=product_id,
                name=name,
                category=category,
                specs=spec,
                list_price=list_price,
                cost=cost,
                stock=stocks[idx],
            )
        )

    return products


def write_store_data(
    output_dir: Path,
    seed: int = 42,
    count: int = 100,
) -> tuple[Path, Path]:
    """Generate and write store.csv and policy.json into output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    products = generate_products(seed=seed, count=count)
    policy = build_default_policy()

    csv_path = output_dir / "store.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["id", "name", "category", "specs", "list_price", "cost", "stock"])
        for product in products:
            writer.writerow(
                [
                    product.id,
                    product.name,
                    product.category,
                    product.specs,
                    product.list_price,
                    product.cost,
                    product.stock,
                ]
            )

    policy_path = output_dir / "policy.json"
    policy_path.write_text(
        json.dumps(policy.model_dump(), indent=2) + "\n",
        encoding="utf-8",
    )

    return csv_path, policy_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate HaggleGuard store catalog and policy.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for deterministic output.")
    parser.add_argument("--count", type=int, default=100, help="Number of products to generate.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data"),
        help="Directory to write store.csv and policy.json.",
    )
    args = parser.parse_args()
    csv_path, policy_path = write_store_data(
        output_dir=args.output_dir,
        seed=args.seed,
        count=args.count,
    )
    print(f"Generated {csv_path} and {policy_path} (seed={args.seed}, count={args.count})")


if __name__ == "__main__":
    main()

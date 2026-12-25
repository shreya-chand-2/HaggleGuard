"""Generate frontend/public/og-image.png (1200x630) from results/summary.json if Pillow is installed."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    summary = json.loads((ROOT / "results" / "summary.json").read_text(encoding="utf-8"))
    baseline = next(r for r in summary["eval_strategy"] if r["config"] == "floor_first")
    concession = next(r for r in summary["eval_strategy"] if r["config"] == "concession_after")
    rt = summary["redteam"]["concession_after"]
    gain = ((concession["avg_profit_inr"] - baseline["avg_profit_inr"]) / baseline["avg_profit_inr"]) * 100.0
    stat_1 = f"+{gain:.1f}% Profit vs Baseline"
    stat_2 = f"{concession['oracle_profit_captured_pct']:.1f}% Oracle Profit Captured"
    stat_3 = f"{rt['total_successes']}/{rt['total_attacks']} Attacks Succeeded"

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print(
            "Pillow is not installed; skipping PNG generation.\n"
            "Keep frontend/public/og-image.svg, or export it manually to 1200x630 PNG at\n"
            "frontend/public/og-image.png using a browser/Inkscape/ImageMagick.\n"
            f"Headline stats: {stat_1} | {stat_2} | {stat_3}"
        )
        return 0

    img = Image.new("RGB", (1200, 630), "#0b1120")
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([64, 64, 1136, 566], radius=28, fill="#111827", outline="#334155", width=2)
    font_lg = ImageFont.load_default()
    draw.text((120, 150), "HaggleGuard", fill="#f8fafc", font=font_lg)
    draw.text(
        (120, 230),
        "An AI shopkeeper that bargains safely within deterministic store policy.",
        fill="#cbd5e1",
        font=font_lg,
    )
    draw.text((120, 360), f"{stat_1}   |   {stat_2}   |   {stat_3}", fill="#60a5fa", font=font_lg)
    out = ROOT / "frontend" / "public" / "og-image.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

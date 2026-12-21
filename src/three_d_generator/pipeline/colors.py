import json
from pathlib import Path

from three_d_generator.integrations.ai import default_ai, read_prompt

# The 3MF has one filament per palette color (8 fit two AMS units), so a buyer with these spools prints every product.
PALETTE = {
    "white": "#FFFFFF",
    "black": "#000000",
    "gray": "#8E9089",
    "brown": "#6F5034",
    "beige": "#F7E6DE",
    "red": "#C12E1F",
    "green": "#00AE42",
    "blue": "#A8C6EE",
}


def pick_colors(product_dir: Path, product: dict, parts: list[dict]) -> None:
    listing = "\n".join(f"- {part['id']}: {part['name']}, {part['description']}" for part in parts)
    prompt = read_prompt("pick_colors").format(palette=", ".join(PALETTE), parts=listing)
    answer = default_ai().ask(prompt, [product_dir / product["scene"]])
    colors = answer.get("colors")
    if not isinstance(colors, dict):
        raise ValueError(f"AI answer has no 'colors' object:\n{json.dumps(answer, indent=4)}")

    wrong = {part["id"]: colors.get(part["id"]) for part in parts if colors.get(part["id"]) not in PALETTE}
    if wrong:
        raise ValueError(f"AI picked missing or unknown colors {wrong}, expected one of {list(PALETTE)}")
    for part in parts:
        part["color"] = colors[part["id"]]

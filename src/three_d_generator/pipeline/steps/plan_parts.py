import json
from pathlib import Path

from three_d_generator.integrations.ai import default_ai, read_prompt
from three_d_generator.packaging.bambu_project import BED_MM
from three_d_generator.pipeline.colors import pick_colors
from three_d_generator.product.model import SLUG, PartKind, PartStatus
from three_d_generator.product.store import load_product, save_product

MAX_PARTS = 14
BASE_SIZE_MM = int(BED_MM * 0.92)
MIN_PART_MM = 10
MAX_PART_MM = 60
FIELD_TYPES = {"id": str, "name": str, "description": str, "kind": str, "count": int, "bbox": list, "relativeSize": int | float}


def __target_size_mm(part: dict) -> int:
    if part["kind"] == PartKind.BASE:
        return BASE_SIZE_MM
    return min(max(round(BASE_SIZE_MM * part["relativeSize"]), MIN_PART_MM), MAX_PART_MM)


def __is_bbox(bbox: list) -> bool:
    return len(bbox) == 4 and all(isinstance(value, int | float) and 0 <= value <= 1 for value in bbox) and bbox[0] < bbox[2] and bbox[1] < bbox[3]


def __part_errors(part: dict) -> list[str]:
    wrong = [field for field, kind in FIELD_TYPES.items() if not isinstance(part.get(field), kind)]
    if wrong:
        return [f"missing or wrong type of fields {wrong}"]
    checks = {
        "id is not a lowercase slug": SLUG.fullmatch(part["id"]),
        f"kind is not in {[str(kind) for kind in PartKind]}": part["kind"] in PartKind,
        "count is less than 1": part["count"] >= 1,
        "bbox is not [x0, y0, x1, y1] in [0, 1] with x0 < x1 and y0 < y1": __is_bbox(part["bbox"]),
        "relativeSize is not in (0, 1]": 0 < part["relativeSize"] <= 1,
    }
    return [message for message, ok in checks.items() if not ok]


def __plan_errors(answer: dict) -> list[str]:
    parts = answer.get("parts")
    if not isinstance(parts, list) or not all(isinstance(part, dict) for part in parts):
        return ["'parts' is not a list of objects"]
    errors = [f"part {index} ({part.get('id')}): {error}" for index, part in enumerate(parts) for error in __part_errors(part)]
    ids = [part.get("id") for part in parts]
    if len(ids) != len(set(ids)):
        errors.append(f"ids are not unique: {ids}")
    bases = sum(part.get("kind") == PartKind.BASE for part in parts)
    if bases != 1:
        errors.append(f"expected exactly 1 base, got {bases}")
    if len(parts) > MAX_PARTS:
        errors.append(f"expected at most {MAX_PARTS} parts, got {len(parts)}")
    return errors


def plan_parts(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    if product["parts"] and not redo:
        print("plan: parts already planned")
        return

    answer = default_ai().ask(read_prompt("plan_parts"), [product_dir / product["scene"]])
    errors = __plan_errors(answer)
    if errors:
        raise ValueError("Invalid parts plan:\n" + "\n".join(errors) + "\n" + json.dumps(answer, indent=4))

    product["parts"] = [{**part, "targetSizeMm": __target_size_mm(part), "status": PartStatus.UNSET} for part in answer["parts"]]
    pick_colors(product_dir, product, product["parts"])
    save_product(product_dir, product)
    for part in product["parts"]:
        print(f"{part['id']}: {part['kind']} x{part['count']}, {part['targetSizeMm']} mm, {part['color']}")

import json
from pathlib import Path

from PIL import Image, ImageOps

from three_d_generator.integrations.ai import default_ai, read_prompt
from three_d_generator.packaging.bambu_project import BED_MM
from three_d_generator.pipeline.colors import pick_colors
from three_d_generator.product.model import SLUG, PartKind, PartStatus, selected_parts
from three_d_generator.product.store import load_product, part_dir, save_product

MAX_PARTS = 14
BASE_SIZE_MM = int(BED_MM * 0.92)
MIN_PART_MM = 10
MAX_PART_MM = 60
FIELD_TYPES = {"id": str, "name": str, "description": str, "kind": str, "count": int, "bbox": list}


CROP_FILE = "crop.png"
__MARGIN = 0.08


def __crop_box(bbox: list[float], size: tuple[int, int]) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = bbox
    margin_x, margin_y = (x1 - x0) * __MARGIN, (y1 - y0) * __MARGIN
    width, height = size
    left = min(width - 1, round(max(0.0, x0 - margin_x) * width))
    top = min(height - 1, round(max(0.0, y0 - margin_y) * height))
    right = max(left + 1, round(min(1.0, x1 + margin_x) * width))
    bottom = max(top + 1, round(min(1.0, y1 + margin_y) * height))
    return left, top, right, bottom


def crop_parts(product_dir: Path, product: dict, parts: list[dict]) -> tuple[int, int]:
    with Image.open(product_dir / product["scene"]) as scene:
        ImageOps.exif_transpose(scene, in_place=True)
        for part in parts:
            box = __crop_box(part["bbox"], scene.size)
            scene.crop(box).save(part_dir(product_dir, part["id"]) / CROP_FILE)
            part["crop"] = CROP_FILE
            print(f"{part['id']}: cropped {box}")
        return scene.size


def __target_size_mm(part: dict) -> int:
    if part["kind"] == PartKind.BASE:
        return BASE_SIZE_MM
    return min(max(round(BASE_SIZE_MM * part["relativeSize"]), MIN_PART_MM), MAX_PART_MM)


def planned_part(part: dict) -> dict:
    return {**part, "targetSizeMm": __target_size_mm(part), "status": PartStatus.UNSET}


def __is_bbox(bbox: list) -> bool:
    return len(bbox) == 4 and all(type(value) in (int, float) and 0 <= value <= 1 for value in bbox) and bbox[0] < bbox[2] and bbox[1] < bbox[3]


def part_errors(part: dict) -> list[str]:
    wrong = [field for field, kind in FIELD_TYPES.items() if not isinstance(part.get(field), kind)]
    if wrong:
        return [f"missing or wrong type of fields {wrong}"]
    checks = {
        "id is not a lowercase slug": SLUG.fullmatch(part["id"]),
        f"kind is not in {[str(kind) for kind in PartKind]}": part["kind"] in PartKind,
        "count is less than 1": part["count"] >= 1,
        "bbox is not [x0, y0, x1, y1] in [0, 1] with x0 < x1 and y0 < y1": __is_bbox(part["bbox"]),
    }
    return [message for message, ok in checks.items() if not ok]


def __plan_errors(answer: dict) -> list[str]:
    parts = answer.get("parts")
    if not isinstance(parts, list) or not all(isinstance(part, dict) for part in parts):
        return ["'parts' is not a list of objects"]
    errors = [f"part {index} ({part.get('id')}): {error}" for index, part in enumerate(parts) for error in part_errors(part)]
    for index, part in enumerate(parts):
        size = part.get("relativeSize")
        if type(size) not in (int, float) or not 0 < size <= 1:
            errors.append(f"part {index} ({part.get('id')}): relativeSize is not in (0, 1]")
    ids = [part.get("id") for part in parts]
    if len(ids) != len(set(ids)):
        errors.append(f"ids are not unique: {ids}")
    bases = sum(part.get("kind") == PartKind.BASE for part in parts)
    if bases != 1:
        errors.append(f"expected exactly 1 base, got {bases}")
    if len(parts) > MAX_PARTS:
        errors.append(f"expected at most {MAX_PARTS} parts, got {len(parts)}")
    return errors


def __replan(product_dir: Path, product: dict, part_ids: list[str]) -> None:
    ai = default_ai()
    prompt = read_prompt("replan_part")
    for part in selected_parts(product, part_ids):
        target = {key: part[key] for key in ("id", "name", "kind", "bbox")}
        answer = ai.ask(f"{prompt}\n{json.dumps(target)}", [product_dir / product["scene"]])
        for key in ("name", "description"):
            if not isinstance(answer.get(key), str) or not answer[key].strip():
                raise ValueError(f"{part['id']}: invalid {key} in plan: {answer}")
            part[key] = answer[key].strip()
        print(f"{part['id']}: {part['name']}")
    save_product(product_dir, product)


def plan_parts(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    if product["parts"] and not redo:
        print("plan: parts already planned")
        return

    if part_ids:
        __replan(product_dir, product, part_ids)
        return

    answer = default_ai().ask(read_prompt("plan_parts"), [product_dir / product["scene"]])
    errors = __plan_errors(answer)
    if errors:
        raise ValueError("Invalid parts plan:\n" + "\n".join(errors) + "\n" + json.dumps(answer, indent=4))

    product["parts"] = [planned_part(part) for part in answer["parts"]]
    pick_colors(product_dir, product, product["parts"])
    crop_parts(product_dir, product, product["parts"])
    save_product(product_dir, product)
    for part in product["parts"]:
        print(f"{part['id']}: {part['kind']} x{part['count']}, {part['targetSizeMm']} mm, {part['color']}")

from pathlib import Path

from PIL import Image

from three_d_generator.integrations.ai import default_ai, read_prompt
from three_d_generator.product.model import PartKind, PartStatus, selected_parts
from three_d_generator.product.store import load_product, part_dir, save_product

CROP_FILE = "crop.png"
REFERENCE_FILE = "reference.png"
__MARGIN = 0.08


def __crop_box(bbox: list[float], size: tuple[int, int]) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = bbox
    margin_x, margin_y = (x1 - x0) * __MARGIN, (y1 - y0) * __MARGIN
    width, height = size
    return (
        round(max(0.0, x0 - margin_x) * width),
        round(max(0.0, y0 - margin_y) * height),
        round(min(1.0, x1 + margin_x) * width),
        round(min(1.0, y1 + margin_y) * height),
    )


def __crop(product_dir: Path, product: dict, parts: list[dict]) -> None:
    with Image.open(product_dir / product["scene"]) as scene:
        for part in parts:
            box = __crop_box(part["bbox"], scene.size)
            scene.crop(box).save(part_dir(product_dir, part["id"]) / CROP_FILE)
            part["crop"] = CROP_FILE
            print(f"{part['id']}: cropped {box}")


def __pending_parts(product_dir: Path, product: dict, part_ids: list[str] | None, redo: bool) -> list[dict]:
    pending = []
    for part in selected_parts(product, part_ids):
        if redo:
            part.pop("reference", None)
        reference = part.setdefault("reference", {})
        if "file" not in reference and not redo and (part_dir(product_dir, part["id"]) / REFERENCE_FILE).exists():
            reference["file"] = REFERENCE_FILE
            print(f"{part['id']}: keeps the existing {REFERENCE_FILE}")
        if "file" not in reference:
            pending.append(part)
    return pending


def __prompt(product: dict, part: dict) -> str:
    if part["kind"] != PartKind.BASE:
        return read_prompt("reference_image").format(name=part["name"], description=part["description"], kind=part["kind"], targetSizeMm=part["targetSizeMm"])
    loose = [other["name"] for other in product["parts"] if other["kind"] != PartKind.BASE and other["status"] != PartStatus.DECLINED]
    return read_prompt("base_image").format(description=part["description"], loose_parts=", ".join(loose))


def make_references(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    parts = __pending_parts(product_dir, product, part_ids, redo)
    __crop(product_dir, product, parts)
    save_product(product_dir, product)
    ai = default_ai()
    for part in parts:
        folder = part_dir(product_dir, part["id"])
        ai.generate_image(__prompt(product, part), [folder / part["crop"]], folder / REFERENCE_FILE)
        part["reference"] = {"file": REFERENCE_FILE}
        save_product(product_dir, product)
        print(f"{part['id']}: {REFERENCE_FILE}")

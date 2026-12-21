import re
from pathlib import Path

from three_d_generator.integrations.ai import default_ai, read_prompt
from three_d_generator.pipeline.steps.plan_parts import crop_parts
from three_d_generator.product.model import PartKind, PartStatus, selected_parts
from three_d_generator.product.store import load_product, part_dir, save_product

REFERENCE_FILE = "reference.png"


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
    template = part.get("referencePrompt") or read_prompt("base_image" if part["kind"] == PartKind.BASE else "reference_image")
    loose = [other["name"] for other in product["parts"] if other["kind"] != PartKind.BASE and other["status"] != PartStatus.DECLINED]
    values = {key: part[key] for key in ("name", "description", "kind", "targetSizeMm")}
    values["loose_parts"] = ", ".join(loose)
    return re.sub(r"\{(\w+)\}", lambda match: str(values.get(match[1], match[0])), template)


def make_references(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    parts = __pending_parts(product_dir, product, part_ids, redo)
    crop_parts(product_dir, product, parts)
    save_product(product_dir, product)
    ai = default_ai()
    for part in parts:
        folder = part_dir(product_dir, part["id"])
        ai.generate_image(__prompt(product, part), [folder / part["crop"]], folder / REFERENCE_FILE)
        part["reference"] = {"file": REFERENCE_FILE}
        save_product(product_dir, product)
        print(f"{part['id']}: {REFERENCE_FILE}")

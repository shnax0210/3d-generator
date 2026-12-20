import os
from collections.abc import Callable
from functools import partial
from pathlib import Path

from PIL import Image

from three_d_generator.integrations import tripo_studio
from three_d_generator.integrations.ai import read_prompt
from three_d_generator.integrations.http import download
from three_d_generator.integrations.tripo import connect, run_task
from three_d_generator.product.model import PartKind, PartStatus, selected_parts
from three_d_generator.product.store import load_product, part_dir, save_product

CROP_FILE = "crop.png"
REFERENCE_FILE = "reference.png"
BACKEND_ENV = "REFERENCE_BACKEND"
SCALES = {PartKind.BASE: "4:3", PartKind.FIGURE: "1:1", PartKind.ACCESSORY: "1:1"}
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


def __studio_references(product_dir: Path, product: dict, parts: list[dict], save: Callable[[], None]) -> None:
    with tripo_studio.connect() as editor:
        for part in parts:
            folder = part_dir(product_dir, part["id"])
            reference = part["reference"]
            if "taskId" not in reference:
                reference["taskId"] = editor.submit(__prompt(product, part), folder / part["crop"], SCALES[PartKind(part["kind"])])
                save()
                print(f"{part['id']}: image task {reference['taskId']}")
            editor.wait(reference["taskId"], folder / REFERENCE_FILE, part["id"])
            reference["file"] = REFERENCE_FILE
            save()
            print(f"{part['id']}: {REFERENCE_FILE}")


def __split_references(product_dir: Path, product: dict, parts: list[dict], save: Callable[[], None]) -> None:
    with connect() as tripo:
        for part in parts:
            folder = part_dir(product_dir, part["id"])
            reference = part["reference"]
            crop = folder / part["crop"]
            split = run_task(tripo, "tripo_split_image", reference.setdefault("split", {}), lambda: {"resource_key": tripo.upload_image(crop)}, save, f"{part['id']} split")
            arguments = lambda: {"image_id": split["image_ids"][0]}
            upscale = run_task(tripo, "tripo_upscale_image", reference.setdefault("upscale", {}), arguments, save, f"{part['id']} upscale")

            download(tripo.image_asset(upscale["image_ids"][0])["download_url"], folder / REFERENCE_FILE)
            reference["file"] = REFERENCE_FILE
            save()
            print(f"{part['id']}: {REFERENCE_FILE}")


BACKENDS = {"studio": __studio_references, "split": __split_references}


def make_references(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    backend = os.environ.get(BACKEND_ENV, "studio")
    if backend not in BACKENDS:
        raise ValueError(f"{BACKEND_ENV}={backend!r} is unknown, use one of {sorted(BACKENDS)}")
    product = load_product(product_dir)
    save = partial(save_product, product_dir, product)
    parts = __pending_parts(product_dir, product, part_ids, redo)
    __crop(product_dir, product, parts)
    save()
    if parts:
        BACKENDS[backend](product_dir, product, parts, save)

from functools import partial
from pathlib import Path

from three_d_generator.product import load_product, part_dir, save_product, selected_parts
from three_d_generator.tripo import connect, download, run_task

REFERENCE_FILE = "reference.png"


def make_references(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    save = partial(save_product, product_dir, product)

    with connect() as tripo:
        for part in selected_parts(product, part_ids):
            if redo:
                part.pop("reference", None)
            reference = part.setdefault("reference", {})
            if "file" in reference:
                continue

            folder = part_dir(product_dir, part["id"])
            crop = folder / part["crop"]
            split = run_task(tripo, "tripo_split_image", reference.setdefault("split", {}), lambda: {"resource_key": tripo.upload_image(crop)}, save, f"{part['id']} split")
            arguments = lambda: {"image_id": split["image_ids"][0]}
            upscale = run_task(tripo, "tripo_upscale_image", reference.setdefault("upscale", {}), arguments, save, f"{part['id']} upscale")

            download(tripo.image_asset(upscale["image_ids"][0])["download_url"], folder / REFERENCE_FILE)
            reference["file"] = REFERENCE_FILE
            save()
            print(f"{part['id']}: {REFERENCE_FILE}")

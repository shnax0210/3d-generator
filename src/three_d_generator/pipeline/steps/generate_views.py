from functools import partial
from pathlib import Path

from three_d_generator.integrations.http import download
from three_d_generator.integrations.tripo import connect, run_task
from three_d_generator.product.model import selected_parts
from three_d_generator.product.store import load_product, part_dir, save_product

VIEWS_DIR = "views"


def generate_views(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    save = partial(save_product, product_dir, product)

    with connect() as tripo:
        for part in selected_parts(product, part_ids):
            if redo:
                part.pop("views", None)
            views = part.setdefault("views", {})
            if "files" in views:
                continue

            folder = part_dir(product_dir, part["id"])
            reference = folder / part["reference"]["file"]
            task = run_task(tripo, "tripo_generate_multiview_images", views, lambda: {"image_key": tripo.upload_image(reference)}, save, part["id"])

            files = {}
            for image_id in task["image_ids"]:
                asset = tripo.image_asset(image_id)
                files[asset["result_key"]] = f"{VIEWS_DIR}/{asset['result_key']}.png"
                download(asset["download_url"], folder / files[asset["result_key"]])
            views["files"] = files
            save()
            print(f"{part['id']}: views {sorted(files)}")

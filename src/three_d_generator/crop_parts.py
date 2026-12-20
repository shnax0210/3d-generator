from pathlib import Path

from PIL import Image

from three_d_generator.product import load_product, part_dir, save_product, selected_parts

CROP_FILE = "crop.png"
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


def crop_parts(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)

    with Image.open(product_dir / product["scene"]) as scene:
        for part in selected_parts(product, part_ids):
            if "crop" in part and not redo:
                continue

            box = __crop_box(part["bbox"], scene.size)
            scene.crop(box).save(part_dir(product_dir, part["id"]) / CROP_FILE)
            part["crop"] = CROP_FILE
            save_product(product_dir, product)
            print(f"{part['id']}: cropped {box}")

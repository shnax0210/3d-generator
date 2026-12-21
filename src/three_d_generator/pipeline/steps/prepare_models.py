import traceback
from pathlib import Path

from three_d_generator.mesh.prep import prepare
from three_d_generator.product.model import face_limit, reject, selected_parts
from three_d_generator.product.store import load_product, part_dir, save_product

STL_FILE = "model.stl"


def prepare_models(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    for part in selected_parts(product, part_ids):
        if not __is_pending(part, redo):
            continue
        folder = part_dir(product_dir, part["id"])
        try:
            mesh = prepare(folder / part["model"]["raw"], face_limit(part), part["targetSizeMm"])
        except ValueError as error:
            traceback.print_exc()
            reject(part, f"cannot prepare the mesh: {error}")
            save_product(product_dir, product)
            if redo and part_ids == [part["id"]]:
                raise
            continue
        mesh.export(folder / STL_FILE)
        part["model"]["stl"] = STL_FILE
        save_product(product_dir, product)
        print(f"{part['id']}: {len(mesh.faces)} faces, size {mesh.extents.round(1).tolist()} mm")


def __is_pending(part: dict, redo: bool) -> bool:
    model = part.get("model", {})
    return bool(model.get("raw")) and (redo or not model.get("stl"))

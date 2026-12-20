from functools import partial
from pathlib import Path

import numpy as np
import trimesh

from three_d_generator.integrations.http import download
from three_d_generator.integrations.tripo import connect, run_task
from three_d_generator.product.model import FACE_BUDGETS, PartKind, selected_parts
from three_d_generator.product.store import load_product, part_dir, save_product

RAW_FILE = "raw.glb"
VIEWS = ["front", "left", "back", "right"]
# Tripo meshes at the print face budget stay watertight; local decimation can pinch thin features.
__MODEL_ARGUMENTS = {"family": "hd", "model_version": "v3.5-20261108", "texture": False, "geometry_quality": "standard"}
# Tripo STL exports are Z-up with the front facing +X; the contract needs glTF Y-up with the front facing +Z.
__TRIPO_STL_TO_GLTF = trimesh.transformations.concatenate_matrices(
    trimesh.transformations.rotation_matrix(-np.pi / 2, [0, 1, 0]),
    trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]),
)


def __save_glb(stl_url: str, glb: Path) -> None:
    # Tripo GLB exports use EXT_meshopt_compression, which trimesh cannot read.
    stl = glb.with_suffix(".stl")
    download(stl_url, stl)
    mesh = trimesh.load(stl, force="mesh")
    mesh.apply_transform(__TRIPO_STL_TO_GLTF)
    mesh.export(glb)
    stl.unlink()


def generate_models(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    save = partial(save_product, product_dir, product)

    with connect() as tripo:
        # ponytail: one part at a time; submit-all-then-wait is faster but plan concurrency slots are limited.
        for part in selected_parts(product, part_ids):
            if redo:
                part.pop("model", None)
            model = part.setdefault("model", {})
            if "raw" in model:
                continue

            folder = part_dir(product_dir, part["id"])
            views = {view: folder / part["views"]["files"][view] for view in VIEWS}
            face_limit = FACE_BUDGETS[PartKind(part["kind"])]
            arguments = lambda: {**__MODEL_ARGUMENTS, "face_limit": face_limit, **{view: tripo.upload_image(file) for view, file in views.items()}}
            model["modelId"] = run_task(tripo, "tripo_multiview_to_model", model, arguments, save, part["id"])["model_ids"][0]
            save()

            arguments = lambda: {"source_model_id": model["modelId"], "format": "stl"}
            export = run_task(tripo, "tripo_export_model", model.setdefault("export", {}), arguments, save, f"{part['id']} export")
            __save_glb(tripo.model_export(export["export_id"])["download_url"], folder / RAW_FILE)
            model["raw"] = RAW_FILE
            save()
            print(f"{part['id']}: {RAW_FILE} {(folder / RAW_FILE).stat().st_size / 1e6:.1f} MB")

from functools import partial
from pathlib import Path

import numpy as np
import trimesh

from three_d_generator.integrations.http import download
from three_d_generator.integrations.tripo import Tripo, connect, run_task
from three_d_generator.product.model import face_limit, selected_parts
from three_d_generator.product.store import load_product, part_dir, save_product

RAW_FILE = "raw.glb"
# Tripo meshes at the print face budget stay watertight; local decimation can pinch thin features.
MODEL_DEFAULTS = {"modelVersion": "v3.5-20261108", "geometryQuality": "standard"}
MAX_FACES = {
    "v3.5-20261108": {"standard": 2_000_000, "detailed": 5_000_000},
    "v3.1-20260211": {"standard": 1_000_000, "detailed": 2_000_000},
}
MIN_FACES = 500
# Tripo STL exports are Z-up with the front facing +X; the contract needs glTF Y-up with the front facing +Z.
__TRIPO_STL_TO_GLTF = trimesh.transformations.concatenate_matrices(
    trimesh.transformations.rotation_matrix(-np.pi / 2, [0, 1, 0]),
    trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]),
)


def model_errors(part: dict) -> list[str]:
    settings = MODEL_DEFAULTS | part
    version, quality = settings["modelVersion"], settings["geometryQuality"]
    if not isinstance(version, str) or version not in MAX_FACES:
        return ["Select a supported Tripo HD version."]
    if not isinstance(quality, str) or quality not in MAX_FACES[version]:
        return ["Select a supported geometry quality."]
    maximum = MAX_FACES[version][quality]
    if "faceLimit" in part and (type(part["faceLimit"]) is not int or not MIN_FACES <= part["faceLimit"] <= maximum):
        return [f"Use a face limit from {MIN_FACES:,} to {maximum:,} for {version} {quality}."]
    return []


def __settings(part: dict) -> dict:
    errors = model_errors(part)
    if errors:
        raise ValueError(f"{part['id']}: {errors}")
    return {key: part.get(key, default) for key, default in MODEL_DEFAULTS.items()} | {"faceLimit": face_limit(part)}


def __arguments(tripo: Tripo, settings: dict, reference: Path) -> dict:
    return {
        "family": "hd", "model_version": settings["modelVersion"], "texture": False,
        "geometry_quality": settings["geometryQuality"], "face_limit": settings["faceLimit"],
        "image_key": tripo.upload_image(reference),
    }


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
            if "settings" not in model:
                model["settings"] = __settings(part) if "idempotencyKey" not in model else MODEL_DEFAULTS | {"faceLimit": face_limit(part)}
            settings = model["settings"]
            if settings.get("modelSource") == "text":
                raise ValueError(f"{part['id']}: cannot resume a text job. Redo Models with a reference image.")
            reference = part.get("reference", {}).get("file")
            if not reference:
                raise ValueError(f"{part['id']}: generate or upload a reference image first")
            arguments = partial(__arguments, tripo, settings, folder / reference)
            model["modelId"] = run_task(tripo, "tripo_image_to_model", model, arguments, save, part["id"])["model_ids"][0]
            save()

            arguments = lambda: {"source_model_id": model["modelId"], "format": "stl"}
            export = run_task(tripo, "tripo_export_model", model.setdefault("export", {}), arguments, save, f"{part['id']} export")
            __save_glb(tripo.model_export(export["export_id"])["download_url"], folder / RAW_FILE)
            model["raw"] = RAW_FILE
            save()
            print(f"{part['id']}: {RAW_FILE} {(folder / RAW_FILE).stat().st_size / 1e6:.1f} MB")

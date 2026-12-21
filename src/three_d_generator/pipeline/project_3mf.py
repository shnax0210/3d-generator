from pathlib import Path

import trimesh

from three_d_generator.mesh.prep import simplify
from three_d_generator.mesh.render import render_plate
from three_d_generator.packaging.bambu_project import BED_MM, Placement, ProjectObject, pack_plates, write_project
from three_d_generator.pipeline.colors import PALETTE, pick_colors
from three_d_generator.product.model import ZIP_LIMIT_BYTES, PartKind, selected_parts
from three_d_generator.product.store import PACKAGE_DIR, PARTS_DIR, load_product, save_product

# ponytail: the finest tolerance whose total faces fit MAX_3MF_FACES wins; the ceiling is one total face budget for all parts, upgrade to a per-part budget.
SIMPLIFY_TOLERANCES_MM = (0.002, 0.005, 0.01, 0.02, 0.05)
MAX_3MF_FACES = 1_800_000
COLORS = list(PALETTE)


def __fill_colors(product_dir: Path, product: dict, parts: list[dict], part_ids: list[str] | None, redo: bool) -> None:
    redo_ids = {part["id"] for part in selected_parts(product, part_ids)} if redo else set()
    targets = [part for part in parts if part["id"] in redo_ids or "color" not in part]
    if not targets:
        return
    pick_colors(product_dir, product, targets)
    save_product(product_dir, product)
    for part in targets:
        print(f"{part['id']}: color {part['color']}")


def __simplify(meshes: list[trimesh.Trimesh], max_faces: int) -> tuple[float, list[trimesh.Trimesh]]:
    for index, tolerance in enumerate(SIMPLIFY_TOLERANCES_MM):
        simplified = [simplify(mesh, SIMPLIFY_TOLERANCES_MM[index::-1]) for mesh in meshes]
        if sum(len(mesh.faces) for mesh in simplified) <= max_faces:
            break
    return tolerance, simplified


def __objects(product_dir: Path, parts: list[dict]) -> list[ProjectObject]:
    meshes = [trimesh.load(product_dir / PARTS_DIR / part["id"] / part["model"]["stl"], force="mesh") for part in parts]
    tolerance, simplified = __simplify(meshes, MAX_3MF_FACES)
    print(f"Simplify tolerance: {tolerance} mm")
    for part, mesh, simple in zip(parts, meshes, simplified):
        print(f"{part['id']}: {len(mesh.faces)} -> {len(simple.faces)} faces, {part['color']}")
    return [ProjectObject(part["name"], mesh, COLORS.index(part["color"]) + 1) for part, mesh in zip(parts, simplified)]


def __plates(parts: list[dict], objects: list[ProjectObject]) -> list[list[Placement]]:
    groups = [[index for index, part in enumerate(parts) if part["kind"] == PartKind.BASE]]
    groups += [[index for index, part in enumerate(parts) if part["kind"] != PartKind.BASE and part["color"] == color] for color in COLORS]
    return [
        plate
        for group in groups
        for plate in pack_plates([(index, *objects[index].mesh.extents[:2]) for index in group for _ in range(parts[index].get("count", 1))])
    ]


def package_3mf(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    if "package" not in product:
        raise ValueError(f"{product_dir}: run the package step first, the 3MF holds the packaged parts")
    parts = [part for part in product["parts"] if part["id"] in product["package"]["parts"]]
    __fill_colors(product_dir, product, parts, part_ids, redo)
    unknown = {part["id"]: part["color"] for part in parts if part["color"] not in PALETTE}
    if unknown:
        raise ValueError(f"Unknown colors {unknown}, expected one of {COLORS}")

    objects = __objects(product_dir, parts)
    plates = __plates(parts, objects)
    thumbnails = [
        render_plate([(objects[place.object_index].mesh, place.x, place.y, PALETTE[parts[place.object_index]["color"]]) for place in plate], BED_MM)
        for plate in plates
    ]

    path = product_dir / PACKAGE_DIR / f"{product['name']}.3mf"
    path.parent.mkdir(exist_ok=True)
    write_project(path, objects, plates, list(PALETTE.values()), thumbnails)
    size = path.stat().st_size
    if size >= ZIP_LIMIT_BYTES:
        raise RuntimeError(f"{path}: {size / 1e6:.1f} MB is over the Etsy limit {ZIP_LIMIT_BYTES / 1e6} MB; lower MAX_3MF_FACES")

    plate_ids = [[parts[place.object_index]["id"] for place in plate] for plate in plates]
    product["project3mf"] = {"file": path.relative_to(product_dir).as_posix(), "plates": plate_ids}
    save_product(product_dir, product)
    print(f"{path}: {size / 1e6:.1f} MB, {len(plates)} plates")
    for number, (plate, ids) in enumerate(zip(plates, plate_ids), start=1):
        print(f"  plate {number} ({parts[plate[0].object_index]['color']}): {', '.join(ids)}")

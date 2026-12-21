from pathlib import Path

import trimesh

from three_d_generator.mesh.check import MIN_WALL_MM, check_mesh
from three_d_generator.mesh.render import render_overview, render_views
from three_d_generator.product.model import PartStatus, accept, reject, selected_parts
from three_d_generator.product.store import load_product, part_dir, save_product

RENDERS_DIR = "renders"
OVERVIEW_FILE = "overview.png"
OVERVIEW_VIEW = "top"


def __check_part(product_dir: Path, part: dict) -> None:
    folder = part_dir(product_dir, part["id"])
    stl_path = folder / part["model"]["stl"]
    check = check_mesh(trimesh.load_mesh(stl_path), part["kind"], part.get("minWallMm", MIN_WALL_MM))
    part["check"] = check
    part["renders"] = [path.relative_to(folder).as_posix() for path in render_views(stl_path, folder / RENDERS_DIR)]
    if not check["passed"]:
        reject(part, "; ".join(check["failures"]))
        part.pop("review", None)
    elif part["status"] == PartStatus.REJECTED:
        accept(part, PartStatus.UNSET)
    print(
        f"{part['id']}: {'PASS' if check['passed'] else 'FAIL'} size={check['sizeMm']} faces={check['faces']} "
        f"wallP5={check['minWallP5Mm']} contact={check['contactAreaMm2']} overhang={check['overhangPct']}% "
        f"bodies={check['bodies']} watertight={check['watertight']} {'; '.join(check['failures'])}"
    )


def __write_overview(product_dir: Path, product: dict) -> None:
    images = [
        (part["name"], part_dir(product_dir, part["id"]) / next(path for path in part["renders"] if Path(path).stem == OVERVIEW_VIEW))
        for part in product["parts"]
        if part["status"] != PartStatus.DECLINED and part.get("renders")
    ]
    if not images:
        return
    render_overview(images, product_dir / OVERVIEW_FILE)
    product["overview"] = OVERVIEW_FILE
    print(f"overview: {len(images)} parts -> {OVERVIEW_FILE}")


def check_models(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    for part in selected_parts(product, part_ids):
        if not part.get("model", {}).get("stl"):
            continue
        if "check" in part and not redo:
            continue
        __check_part(product_dir, part)
        save_product(product_dir, product)
    __write_overview(product_dir, product)
    save_product(product_dir, product)

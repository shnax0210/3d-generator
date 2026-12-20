import filecmp
import shutil
from pathlib import Path

from three_d_generator.paths import PRODUCTS_ROOT
from three_d_generator.product.model import SLUG
from three_d_generator.product.store import PRODUCT_FILE, load_product, save_product


def __check_same_scene(product_dir: Path, scene: Path) -> None:
    stored = product_dir / load_product(product_dir)["scene"]
    if not filecmp.cmp(stored, scene, shallow=False):
        raise ValueError(f"Product {product_dir} already exists with another scene {stored}, choose another name.")


def create_product(scene: Path, name: str, root: Path = PRODUCTS_ROOT) -> Path:
    if not SLUG.fullmatch(name):
        raise ValueError(f"Product name must be a slug of lowercase letters, digits and dashes: {name!r}")

    product_dir = root / name
    if (product_dir / PRODUCT_FILE).exists():
        __check_same_scene(product_dir, scene)
        return product_dir

    product_dir.mkdir(parents=True, exist_ok=True)
    target = product_dir / f"scene{scene.suffix}"
    shutil.copyfile(scene, target)
    save_product(product_dir, {"name": name, "scene": target.name, "parts": []})
    return product_dir

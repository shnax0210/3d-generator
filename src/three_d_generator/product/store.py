import json
from pathlib import Path

from three_d_generator.paths import PRODUCTS_ROOT

PRODUCT_FILE = "product.json"
PARTS_DIR = "parts"
PACKAGE_DIR = "package"


def __product_file(product_dir: Path) -> Path:
    return product_dir / PRODUCT_FILE


def last_product_dir(root: Path = PRODUCTS_ROOT) -> Path:
    return max(root.glob(f"*/{PRODUCT_FILE}"), key=lambda path: path.stat().st_mtime).parent


def load_product(product_dir: Path) -> dict:
    return json.loads(__product_file(product_dir).read_text(encoding="utf-8"))


def save_product(product_dir: Path, product: dict) -> None:
    product_dir.mkdir(parents=True, exist_ok=True)
    __product_file(product_dir).write_text(json.dumps(product, indent=4, ensure_ascii=False), encoding="utf-8")


def part_dir(product_dir: Path, part_id: str) -> Path:
    path = product_dir / PARTS_DIR / part_id
    path.mkdir(parents=True, exist_ok=True)
    return path

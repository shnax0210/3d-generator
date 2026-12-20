import argparse
import json
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path

PRODUCTS_ROOT = Path("data/products")
PRODUCT_FILE = "product.json"
PARTS_DIR = "parts"

Step = Callable[[Path, list[str] | None, bool], None]


class PartStatus(StrEnum):
    UNSET = "UNSET"
    APPROVED = "APPROVED"
    DECLINED = "DECLINED"
    REJECTED = "REJECTED"


class PartKind(StrEnum):
    BASE = "base"
    FIGURE = "figure"
    ACCESSORY = "accessory"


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


def __is_selected(part: dict, part_ids: list[str] | None) -> bool:
    if part["status"] == PartStatus.DECLINED:
        return False
    if part_ids is None:
        return part["status"] != PartStatus.REJECTED
    return part["id"] in part_ids


def selected_parts(product: dict, part_ids: list[str] | None) -> list[dict]:
    unknown = set(part_ids or []) - {part["id"] for part in product["parts"]}
    if unknown:
        raise ValueError(f"Unknown part ids: {sorted(unknown)}")
    return [part for part in product["parts"] if __is_selected(part, part_ids)]


def reject(part: dict, reason: str) -> None:
    part["status"] = PartStatus.REJECTED
    part["rejectReason"] = reason


def accept(part: dict, status: PartStatus) -> None:
    part["status"] = status
    part.pop("rejectReason", None)


def add_step_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-i", "--input", help=f"Path to the product folder, the last changed folder in {PRODUCTS_ROOT} by default.")
    parser.add_argument("-p", "--part", nargs="+", help="Part ids to process, all parts by default. Named REJECTED parts are processed too.")
    parser.add_argument("-rd", "--redo", action="store_true", help="Redo work that is already done.")


def step_args(args: argparse.Namespace) -> tuple[Path, list[str] | None, bool]:
    return Path(args.input) if args.input else last_product_dir(), args.part, args.redo


def run_step_script(step: Step, description: str) -> None:
    parser = argparse.ArgumentParser(description=description)
    add_step_args(parser)
    step(*step_args(parser.parse_args()))

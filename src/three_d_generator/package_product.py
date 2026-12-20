import zlib
from pathlib import Path
from typing import NamedTuple
from zipfile import ZIP_DEFLATED, ZipFile

from three_d_generator.product import PARTS_DIR, PartStatus, load_product, save_product

PACKAGE_DIR = "package"
ZIP_LIMIT_BYTES = 19_500_000
MAX_ZIPS = 5
__ENTRY_OVERHEAD_BYTES = 512
__EXCLUDED = (PartStatus.DECLINED, PartStatus.REJECTED)


class __Entry(NamedTuple):
    part_id: str
    path: Path
    arcname: str
    size: int


def __arcname(part: dict) -> str:
    count = part.get("count", 1)
    return f"{part['id']}_x{count}.stl" if count > 1 else f"{part['id']}.stl"


def __entry(product_dir: Path, part: dict) -> __Entry:
    path = product_dir / PARTS_DIR / part["id"] / part["model"]["stl"]
    return __Entry(part["id"], path, __arcname(part), len(zlib.compress(path.read_bytes(), 9)) + __ENTRY_OVERHEAD_BYTES)


def __packable_parts(product: dict) -> list[dict]:
    parts = [part for part in product["parts"] if part["status"] not in __EXCLUDED]
    for part in parts:
        if "stl" not in part.get("model", {}):
            print(f"{part['id']}: skipped, no model.stl")
    return [part for part in parts if "stl" in part.get("model", {})]


# ponytail: every STL is compressed twice (once to size it, once into the zip); cache the deflate streams if packaging gets slow.
def __bins(entries: list[__Entry]) -> list[list[__Entry]]:
    bins: list[list[__Entry]] = []
    for entry in sorted(entries, key=lambda item: item.size, reverse=True):
        if entry.size > ZIP_LIMIT_BYTES:
            raise ValueError(f"{entry.part_id}: compressed STL is {entry.size / 1e6:.1f} MB, more than the zip limit {ZIP_LIMIT_BYTES / 1e6} MB")
        target = next((items for items in bins if sum(item.size for item in items) + entry.size <= ZIP_LIMIT_BYTES), None)
        if target is None:
            target = []
            bins.append(target)
        target.append(entry)

    if len(bins) > MAX_ZIPS:
        raise ValueError(f"Package needs {len(bins)} zips, Etsy allows at most {MAX_ZIPS}; reduce face budgets or parts")
    return bins


def __write_zip(path: Path, entries: list[__Entry]) -> None:
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for entry in entries:
            archive.write(entry.path, entry.arcname)

    size = path.stat().st_size
    if size >= ZIP_LIMIT_BYTES:
        raise RuntimeError(f"{path}: {size / 1e6:.1f} MB is over the zip limit {ZIP_LIMIT_BYTES / 1e6} MB")
    print(f"{path}: {size / 1e6:.1f} MB, parts: {', '.join(entry.part_id for entry in entries)}")


def package_product(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    parts = __packable_parts(product)
    if not parts:
        raise ValueError(f"{product_dir}: no parts to package")

    package_dir = product_dir / PACKAGE_DIR
    package_dir.mkdir(exist_ok=True)
    for old_zip in package_dir.glob("*.zip"):
        old_zip.unlink()

    files = []
    for number, entries in enumerate(__bins([__entry(product_dir, part) for part in parts]), start=1):
        path = package_dir / f"{product['name']}-{number}.zip"
        __write_zip(path, entries)
        files.append(path.relative_to(product_dir).as_posix())

    product["package"] = {"files": files, "parts": [part["id"] for part in parts]}
    save_product(product_dir, product)

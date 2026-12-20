from pathlib import Path

from three_d_generator.product.model import NOT_PACKAGED, PartStatus
from three_d_generator.product.store import load_product


def __part_line(part: dict) -> str:
    count = part.get("count", 1)
    return f"{part['id']} x{count}" if count > 1 else part["id"]


def __project_line(product_dir: Path, project: dict) -> str:
    return f"{project['file']}: {(product_dir / project['file']).stat().st_size / 1e6:.1f} MB, {len(project['plates'])} plates"


def summary(product_dir: Path) -> str:
    product = load_product(product_dir)
    package = product.get("package", {"files": [], "parts": []})
    parts = product["parts"]
    packaged = set(package["parts"])

    sections = {
        "Packaged parts": [__part_line(part) for part in parts if part["id"] in packaged],
        "Rejected parts": [f"{part['id']}: {part['rejectReason']}" for part in parts if part["status"] == PartStatus.REJECTED],
        "Declined parts": [part["id"] for part in parts if part["status"] == PartStatus.DECLINED],
        "Other not packaged parts": [
            f"{part['id']} ({part['status']})" for part in parts if part["id"] not in packaged and part["status"] not in NOT_PACKAGED
        ],
        "Zip files": [f"{file}: {(product_dir / file).stat().st_size / 1e6:.1f} MB" for file in package["files"]],
        "Bambu Studio project": [__project_line(product_dir, product["project3mf"])] if "project3mf" in product else [],
    }

    lines = [f"Product {product['name']}: {product_dir}"]
    for title, items in sections.items():
        lines.append(f"{title} ({len(items)}):")
        lines.extend(f"  {item}" for item in items)
    return "\n".join(lines)

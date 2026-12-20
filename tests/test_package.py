import os
import tempfile
from pathlib import Path
from zipfile import ZipFile

from three_d_generator.pipeline.zips import package_zips
from three_d_generator.product.model import ZIP_LIMIT_BYTES, PartStatus
from three_d_generator.product.store import load_product, part_dir, save_product

statuses = [PartStatus.UNSET] * 4 + [PartStatus.APPROVED, PartStatus.REJECTED, PartStatus.DECLINED]

with tempfile.TemporaryDirectory() as temp:
    product_dir = Path(temp) / "noise"
    parts = [
        {"id": f"part{index}", "count": 2 if index == 0 else 1, "status": status, "model": {"stl": "model.stl"}}
        for index, status in enumerate(statuses)
    ]
    save_product(product_dir, {"name": "noise", "scene": "scene.jpg", "parts": parts})
    for part in parts:
        (part_dir(product_dir, part["id"]) / "model.stl").write_bytes(os.urandom(7_000_000))

    package_zips(product_dir, None, False)

    package = load_product(product_dir)["package"]
    names = {name for file in package["files"] for name in ZipFile(product_dir / file).namelist()}
    assert len(package["files"]) == 3, package
    assert all((product_dir / file).stat().st_size < ZIP_LIMIT_BYTES for file in package["files"])
    assert package["parts"] == [f"part{index}" for index in range(5)], package
    assert names == {"part0_x2.stl", "part1.stl", "part2.stl", "part3.stl", "part4.stl"}, names

print("test_package: OK")

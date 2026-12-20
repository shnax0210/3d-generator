from pathlib import Path

from three_d_generator.pipeline.project_3mf import package_3mf
from three_d_generator.pipeline.zips import package_zips


def package_product(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    package_zips(product_dir, part_ids, redo)
    package_3mf(product_dir, part_ids, redo)

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from three_d_generator.pipeline.steps.plan_parts import __plan_errors, __target_size_mm, plan_parts
from three_d_generator.product.store import load_product, save_product


def part(kind: str, relative_size: float) -> dict:
    return {"id": kind, "name": kind, "description": kind, "kind": kind, "count": 1, "bbox": [0, 0, 1, 1], "relativeSize": relative_size}


def test_base_size_fits_the_bed() -> None:
    assert __target_size_mm(part("base", 1)) == 235


def test_part_size_is_scaled_from_the_base() -> None:
    assert __target_size_mm(part("figure", 0.16)) == 38


def test_small_part_is_clamped_to_min() -> None:
    assert __target_size_mm(part("accessory", 0.01)) == 10


def test_large_part_is_clamped_to_max() -> None:
    assert __target_size_mm(part("figure", 0.9)) == 60


def test_plan_rejects_relative_size_out_of_range() -> None:
    assert __plan_errors({"parts": [part("base", 1), part("figure", 0.2)]}) == []
    for relative_size in [0, -0.1, 1.5]:
        errors = __plan_errors({"parts": [part("base", 1), part("figure", relative_size)]})
        assert any("relativeSize" in error for error in errors), errors


def test_replan_only_selected_part() -> None:
    base = part("base", 1) | {"status": "APPROVED"}
    figure = part("figure", 0.2) | {"status": "UNSET", "targetSizeMm": 40, "referencePrompt": "Test"}
    with TemporaryDirectory() as folder, patch("three_d_generator.pipeline.steps.plan_parts.default_ai") as ai:
        product_dir = Path(folder)
        save_product(product_dir, {"scene": "scene.jpg", "parts": [base, figure]})
        ai.return_value.ask.return_value = {"name": "Deer", "description": "Brown", "id": "new", "count": 3}
        plan_parts(product_dir, ["figure"], True)
        assert load_product(product_dir)["parts"] == [base, figure | {"name": "Deer", "description": "Brown"}]


for test in [
    test_replan_only_selected_part,
    test_base_size_fits_the_bed,
    test_part_size_is_scaled_from_the_base,
    test_small_part_is_clamped_to_min,
    test_large_part_is_clamped_to_max,
    test_plan_rejects_relative_size_out_of_range,
]:
    test()
    print(f"{test.__name__}: ok")

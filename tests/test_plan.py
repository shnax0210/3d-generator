from three_d_generator.pipeline.steps.plan_parts import __plan_errors, __target_size_mm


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


for test in [
    test_base_size_fits_the_bed,
    test_part_size_is_scaled_from_the_base,
    test_small_part_is_clamped_to_min,
    test_large_part_is_clamped_to_max,
    test_plan_rejects_relative_size_out_of_range,
]:
    test()
    print(f"{test.__name__}: ok")

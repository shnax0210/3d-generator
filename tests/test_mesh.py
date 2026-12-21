import tempfile
from pathlib import Path

import numpy as np
import trimesh

from three_d_generator.mesh.check import check_mesh
from three_d_generator.mesh.prep import cut_flat_bottom, decimate, lay_flat, load_z_up, prepare, repair
from three_d_generator.product.model import FACE_BUDGETS, PartKind


def test_repair_fills_hole() -> None:
    box = trimesh.creation.box()
    box.update_faces(np.arange(2, len(box.faces)))
    assert not box.is_watertight
    assert repair(box).is_watertight


def test_repair_drops_tiny_body_and_unites_overlaps() -> None:
    tiny = trimesh.creation.box(extents=[0.01] * 3)
    tiny.apply_translation([5, 0, 0])
    overlapping = trimesh.creation.box()
    overlapping.apply_translation([0.5, 0, 0])
    repaired = repair(trimesh.util.concatenate([trimesh.creation.box(), overlapping, tiny]))
    assert repaired.is_watertight
    assert repaired.body_count == 1
    assert np.allclose(repaired.extents, [1.5, 1, 1])


def test_cut_flat_bottom_gives_planar_base() -> None:
    mesh = cut_flat_bottom(trimesh.creation.icosphere(subdivisions=4), 0.1)
    z_min = mesh.bounds[0, 2]
    bottom = np.all(np.isclose(mesh.vertices[mesh.faces][:, :, 2], z_min), axis=1)
    assert mesh.is_watertight
    assert np.allclose(mesh.face_normals[bottom], [0, 0, -1])
    assert mesh.area_faces[bottom].sum() > 1.0


def test_decimate_reduces_and_stays_watertight() -> None:
    sphere = trimesh.creation.icosphere(subdivisions=6)
    decimated = decimate(sphere, 10_000)
    assert len(decimated.faces) <= 10_000
    assert decimated.is_watertight
    assert len(decimate(sphere, 1_000_000).faces) == len(sphere.faces)


def test_load_z_up_turns_gltf_front_to_minus_y() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "raw.glb"
        trimesh.creation.cone(radius=0.2, height=1).export(path)
        mesh = load_z_up(path)
    assert np.isclose(mesh.bounds[0, 1], -1)


def test_prepare_places_scaled_model_on_floor() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "raw.glb"
        trimesh.creation.icosphere(subdivisions=7).export(path)
        mesh = prepare(path, FACE_BUDGETS[PartKind.FIGURE], 50)
    assert mesh.is_watertight
    assert len(mesh.faces) <= 200_000
    assert np.isclose(mesh.extents.max(), 50)
    assert np.isclose(mesh.bounds[0, 2], 0)
    assert np.allclose(mesh.bounds[:, :2].sum(axis=0), 0)


def test_lay_flat_turns_upright_plate_flat() -> None:
    assert np.isclose(lay_flat(trimesh.creation.box((20, 3, 17))).extents[2], 3)
    assert np.isclose(lay_flat(trimesh.creation.box((3, 20, 17))).extents[2], 3)


def test_lay_flat_keeps_standing_figure() -> None:
    assert np.allclose(lay_flat(trimesh.creation.box((20, 12, 17))).extents, [20, 12, 17])


def test_small_sphere_passes_check_after_prepare() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "raw.glb"
        trimesh.creation.icosphere(subdivisions=5).export(path)
        check = check_mesh(prepare(path, FACE_BUDGETS[PartKind.ACCESSORY], 10), "accessory")
    assert check["passed"], check["failures"]
    assert check["contactAreaMm2"] < 20


def test_thin_plate_fails_wall_check() -> None:
    check = check_mesh(trimesh.creation.box((30, 30, 0.5)), "accessory")
    assert check["minWallP5Mm"] < 1.2
    assert not check["passed"]
    assert any("walls too thin" in failure for failure in check["failures"])
    assert check_mesh(trimesh.creation.box((30, 30, 0.5)), "accessory", min_wall_mm=0.4)["passed"]


def test_cube_passes_check() -> None:
    check = check_mesh(trimesh.creation.box((20, 20, 20)), "figure")
    assert check["passed"], check["failures"]
    assert abs(check["minWallP5Mm"] - 20) < 0.1
    assert abs(check["contactAreaMm2"] - 400) < 0.1
    assert check["overhangPct"] == 0


def test_two_cubes_fail_body_count() -> None:
    cube = trimesh.creation.box((20, 20, 20))
    check = check_mesh(trimesh.util.concatenate([cube, cube.copy().apply_translation((40, 0, 0))]), "figure")
    assert check["bodies"] == 2
    assert not check["passed"]


for test in [
    test_repair_fills_hole,
    test_repair_drops_tiny_body_and_unites_overlaps,
    test_cut_flat_bottom_gives_planar_base,
    test_decimate_reduces_and_stays_watertight,
    test_load_z_up_turns_gltf_front_to_minus_y,
    test_prepare_places_scaled_model_on_floor,
    test_lay_flat_turns_upright_plate_flat,
    test_lay_flat_keeps_standing_figure,
    test_small_sphere_passes_check_after_prepare,
    test_thin_plate_fails_wall_check,
    test_cube_passes_check,
    test_two_cubes_fail_body_count,
]:
    test()
    print(f"{test.__name__}: ok")

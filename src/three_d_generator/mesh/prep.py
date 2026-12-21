from pathlib import Path

import fast_simplification
import manifold3d
import numpy as np
import trimesh

# ponytail: fixed share of the largest body area; a real but thin detail below it is lost, upgrade to a volume or distance rule.
MIN_BODY_AREA_SHARE = 0.01
# ponytail: fixed cut height; a model that touches the ground at one small point may need a higher cut.
BOTTOM_CUT_SHARE = 0.02
# ponytail: shape-only guess; a thin upright part such as a sign is laid flat too. Upgrade: a per-part "lay flat" flag from the planner.
LAY_FLAT_SHARE = 0.35
Y_UP_TO_Z_UP = trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0])


def prepare(raw_path: Path, max_faces: int, target_size_mm: float) -> trimesh.Trimesh:
    mesh = lay_flat(repair(load_z_up(raw_path)))
    mesh = cut_flat_bottom(mesh, BOTTOM_CUT_SHARE)
    mesh = decimate(mesh, max_faces)
    return place(mesh, target_size_mm)


def load_z_up(path: Path) -> trimesh.Trimesh:
    loaded = trimesh.load(path, force="mesh")
    mesh = trimesh.Trimesh(loaded.vertices, loaded.faces)
    mesh.apply_transform(Y_UP_TO_Z_UP)
    return mesh


def repair(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    mesh = trimesh.Trimesh(mesh.vertices, mesh.faces)
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.update_faces(mesh.unique_faces())
    mesh.remove_unreferenced_vertices()
    mesh.fill_holes()
    mesh.fix_normals()
    mesh = __drop_small_bodies(mesh)
    if mesh.is_watertight and mesh.body_count == 1:
        return mesh

    bodies = [__to_manifold(body) for body in mesh.split(only_watertight=False)]
    return __to_trimesh(manifold3d.Manifold.batch_boolean(bodies, manifold3d.OpType.Add))


def lay_flat(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    thinnest = int(np.argmin(mesh.extents))
    if thinnest == 2 or mesh.extents[thinnest] >= LAY_FLAT_SHARE * mesh.extents.max():
        return mesh
    mesh = mesh.copy()
    mesh.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, np.eye(3)[1 - thinnest]))
    return mesh


def cut_flat_bottom(mesh: trimesh.Trimesh, share: float) -> trimesh.Trimesh:
    z_min, z_max = mesh.bounds[:, 2]
    return __to_trimesh(__to_manifold(mesh).trim_by_plane([0, 0, 1], z_min + share * (z_max - z_min)))


def decimate(mesh: trimesh.Trimesh, max_faces: int) -> trimesh.Trimesh:
    if len(mesh.faces) <= max_faces:
        return mesh
    vertices, faces = fast_simplification.simplify(mesh.vertices, mesh.faces, target_count=max_faces)
    decimated = repair(trimesh.Trimesh(vertices, faces))
    # ponytail: quadric decimation can pinch thin features into non-manifold edges; such a mesh keeps all faces (bigger zip). Upgrade: a topology-preserving remesher.
    return decimated if decimated.is_watertight or not mesh.is_watertight else mesh


def simplify(mesh: trimesh.Trimesh, tolerances_mm: tuple[float, ...]) -> trimesh.Trimesh:
    manifold = __to_manifold(mesh)
    for tolerance in tolerances_mm:
        simplified = __to_trimesh(manifold.simplify(tolerance))
        if simplified.is_watertight:
            return simplified
    return mesh


def place(mesh: trimesh.Trimesh, target_size_mm: float) -> trimesh.Trimesh:
    mesh = mesh.copy()
    mesh.apply_scale(target_size_mm / mesh.extents.max())
    center = mesh.bounds.mean(axis=0)
    mesh.apply_translation([-center[0], -center[1], -mesh.bounds[0, 2]])
    return mesh


def __drop_small_bodies(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    bodies = mesh.split(only_watertight=False)
    if len(bodies) < 2:
        return mesh
    largest = max(body.area for body in bodies)
    return trimesh.util.concatenate([body for body in bodies if body.area >= MIN_BODY_AREA_SHARE * largest])


def __to_manifold(mesh: trimesh.Trimesh) -> manifold3d.Manifold:
    manifold = manifold3d.Manifold(manifold3d.Mesh(
        vert_properties=np.asarray(mesh.vertices, dtype=np.float32),
        tri_verts=np.asarray(mesh.faces, dtype=np.uint32),
    ))
    if manifold.status() != manifold3d.Error.NoError:
        raise ValueError(f"Cannot make the mesh watertight: manifold3d status {manifold.status().name}, {len(mesh.faces)} faces")
    return manifold


def __to_trimesh(manifold: manifold3d.Manifold) -> trimesh.Trimesh:
    mesh = manifold.to_mesh()
    return trimesh.Trimesh(mesh.vert_properties[:, :3], mesh.tri_verts)

import numpy as np
import trimesh

MIN_WALL_MM = 1.2
MIN_CONTACT_MM2 = 20.0
MIN_CONTACT_FOOTPRINT_SHARE = 0.02
MAX_BODIES = 1
WALL_SAMPLES = 20_000
WALL_PERCENTILE = 5
RAY_OFFSET_MM = 1e-3
BOTTOM_TOL_MM = 0.05
BOTTOM_NORMAL_Z = -0.99
OVERHANG_NORMAL_Z = -np.cos(np.radians(45))
STL_HEADER_BYTES = 84
STL_FACE_BYTES = 50


def __min_wall_p5(mesh: trimesh.Trimesh) -> float:
    points, face_index = trimesh.sample.sample_surface(mesh, WALL_SAMPLES, seed=0)
    inward = -mesh.face_normals[face_index]
    locations, ray_index, _ = mesh.ray.intersects_location(points + inward * RAY_OFFSET_MM, inward, multiple_hits=False)
    if len(locations) == 0:
        return 0.0
    return float(np.percentile(np.linalg.norm(locations - points[ray_index], axis=1), WALL_PERCENTILE))


def __bottom_mask(mesh: trimesh.Trimesh) -> np.ndarray:
    at_min_z = mesh.triangles[:, :, 2].max(axis=1) - mesh.bounds[0, 2] < BOTTOM_TOL_MM
    return at_min_z & (mesh.face_normals[:, 2] < BOTTOM_NORMAL_Z)


def __failures(check: dict, min_contact_mm2: float, min_wall_mm: float) -> list[str]:
    rules = [
        (check["watertight"], "mesh is not watertight"),
        (check["bodies"] == MAX_BODIES, f"{check['bodies']} bodies, expected {MAX_BODIES}"),
        (check["minWallP5Mm"] >= min_wall_mm, f"walls too thin: p5 {check['minWallP5Mm']} mm < {min_wall_mm} mm"),
        (check["contactAreaMm2"] >= min_contact_mm2, f"cannot stand: contact {check['contactAreaMm2']} mm2 < {min_contact_mm2:.1f} mm2"),
    ]
    return [reason for ok, reason in rules if not ok]


def check_mesh(mesh: trimesh.Trimesh, kind: str, min_wall_mm: float = MIN_WALL_MM) -> dict:
    # ponytail: same thresholds for every kind; `kind` keeps the agreed signature for per-kind limits later
    bottom = __bottom_mask(mesh)
    overhang = (mesh.face_normals[:, 2] < OVERHANG_NORMAL_Z) & ~bottom
    check = {
        "watertight": bool(mesh.is_watertight),
        "bodies": int(mesh.body_count),
        "minWallP5Mm": round(__min_wall_p5(mesh), 2),
        # ponytail: overhang is reported only; supports are acceptable for FDM
        "overhangPct": round(float(mesh.area_faces[overhang].sum() / mesh.area * 100), 1),
        "contactAreaMm2": round(float(mesh.area_faces[bottom].sum()), 1),
        "sizeMm": [round(float(extent), 1) for extent in mesh.extents],
        "faces": len(mesh.faces),
        "fileSizeMb": round((STL_HEADER_BYTES + STL_FACE_BYTES * len(mesh.faces)) / 1e6, 1),
    }
    min_contact_mm2 = min(MIN_CONTACT_MM2, MIN_CONTACT_FOOTPRINT_SHARE * mesh.extents[0] * mesh.extents[1])
    failures = __failures(check, min_contact_mm2, min_wall_mm)
    return check | {"passed": not failures, "failures": failures}

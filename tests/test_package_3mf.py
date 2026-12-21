import collections
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import trimesh

from three_d_generator.packaging.bambu_project import BED_MM, plate_origin
from three_d_generator.pipeline.project_3mf import SIMPLIFY_TOLERANCES_MM, __simplify
from three_d_generator.pipeline.steps.package_product import package_product
from three_d_generator.product.model import ZIP_LIMIT_BYTES, PartStatus
from three_d_generator.product.store import load_product, part_dir, save_product

CORE = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
PRODUCTION = "{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}"
PARTS = [
    ("base", "base", 1, "white", (235, 233, 10)),
    ("tree", "accessory", 30, "green", (30, 30, 40)),
    ("house", "accessory", 1, "red", (40, 35, 45)),
    ("dog", "figure", 2, "gray", (40, 20, 30)),
]


def metadata(element: ET.Element, key: str) -> str:
    return next(item.get("value") for item in element.findall("metadata") if item.get("key") == key)


with tempfile.TemporaryDirectory() as temp:
    product_dir = Path(temp) / "boxes"
    parts = [
        {"id": part_id, "name": part_id.title(), "kind": kind, "count": count, "color": color, "status": PartStatus.APPROVED, "model": {"stl": "model.stl"}}
        for part_id, kind, count, color, _ in PARTS
    ]
    save_product(product_dir, {"name": "boxes", "scene": "scene.jpg", "parts": parts})
    for part_id, _, _, _, extents in PARTS:
        box = trimesh.creation.box(extents)
        box.apply_translation([0, 0, extents[2] / 2])
        box.export(part_dir(product_dir, part_id) / "model.stl")

    package_product(product_dir, None, False)

    project = load_product(product_dir)["project3mf"]
    path = product_dir / project["file"]
    archive = ZipFile(path)
    names = set(archive.namelist())
    required = {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model", "Metadata/model_settings.config", "Metadata/project_settings.config"}
    assert required <= names, names
    assert path.stat().st_size < ZIP_LIMIT_BYTES

    model = ET.fromstring(archive.read("3D/3dmodel.model"))
    settings = ET.fromstring(archive.read("Metadata/model_settings.config"))
    plates = settings.findall("plate")
    assert len(plates) == 5, project["plates"]
    assert {f"Metadata/plate_{number}.png" for number in range(1, len(plates) + 1)} <= names

    bounds = {}
    for resource in model.iter(f"{CORE}object"):
        component = resource.find(f"{CORE}components/{CORE}component")
        sub_model = ET.fromstring(archive.read(component.get(f"{PRODUCTION}path").lstrip("/")))
        vertices = np.array([[float(vertex.get(axis)) for axis in "xyz"] for vertex in sub_model.iter(f"{CORE}vertex")])
        bounds[resource.get("id")] = (vertices.min(axis=0), vertices.max(axis=0))

    objects = {item.get("id"): item for item in settings.findall("object")}
    instance_plate = {
        (metadata(instance, "object_id"), metadata(instance, "instance_id")): plate_index
        for plate_index, plate in enumerate(plates)
        for instance in plate.findall("model_instance")
    }
    counters: collections.Counter = collections.Counter()
    plate_filaments = collections.defaultdict(set)
    for item in model.iter(f"{CORE}item"):
        object_id = item.get("objectid")
        key = (object_id, str(counters[object_id]))
        counters[object_id] += 1
        assert key in instance_plate, f"instance {key} is on no plate"
        plate_index = instance_plate[key]
        plate_filaments[plate_index].add(metadata(objects[object_id], "extruder"))

        x, y = (float(value) for value in item.get("transform").split()[9:11])
        origin_x, origin_y = plate_origin(plate_index, len(plates))
        low, high = bounds[object_id]
        assert origin_x <= x + low[0] and x + high[0] <= origin_x + BED_MM, (key, x, origin_x)
        assert origin_y <= y + low[1] and y + high[1] <= origin_y + BED_MM, (key, y, origin_y)

    assert len(instance_plate) == sum(counters.values()), "a plate lists an instance with no build item"
    assert {metadata(objects[object_id], "name"): count for object_id, count in counters.items()} == {"Base": 1, "Tree": 30, "House": 1, "Dog": 2}
    assert all(len(filaments) == 1 for filaments in plate_filaments.values()), plate_filaments
    assert project["plates"][0] == ["base"], project["plates"]

sphere = trimesh.creation.icosphere(subdivisions=6)
assert __simplify([sphere], len(sphere.faces))[0] == SIMPLIFY_TOLERANCES_MM[0]
tolerance, (coarse,) = __simplify([sphere], 0)
assert tolerance == SIMPLIFY_TOLERANCES_MM[-1] and coarse.is_watertight and len(coarse.faces) < len(sphere.faces)

print("test_package_3mf: OK")

import json
import math
from pathlib import Path
from typing import NamedTuple
from xml.sax.saxutils import quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

import trimesh

from three_d_generator.paths import TEMPLATES_DIR

BED_MM = 256.0
# The front-left corner of Bambu beds (18 x 28 mm) is an exclusion area, so the front margin is larger.
USABLE_MIN_MM = (8.0, 32.0)
USABLE_MAX_MM = (248.0, 248.0)
# An object alone on a plate, such as a large base, uses the full bed depth to the right of the exclusion area.
SOLO_MIN_MM = (18.0, 0.0)
# Auto brims (5 mm on each side) and tree supports reach past the footprint; a smaller gap makes Bambu Studio report path conflicts.
SPACING_MM = 15.0
# Bambu Studio lays out plates in a grid with a gap of 1/5 of the bed size and finds the plate of an object by its position.
PLATE_STRIDE_MM = BED_MM * 1.2
# Bambu Studio fills missing settings with generic defaults instead of the printer presets, so the project carries the full settings of a P1S with 0.20mm Standard and 8 Bambu PLA Basic filaments.
SETTINGS_TEMPLATE = TEMPLATES_DIR / "bambu_project_settings.json"
MODEL_FILE = "3D/3dmodel.model"
SETTINGS_FILE = "Metadata/project_settings.config"
MODEL_SETTINGS_FILE = "Metadata/model_settings.config"
MODEL_TYPE = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"
NAMESPACES = (
    'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
    'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
    'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p"'
)
CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
 <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
 <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
 <Default Extension="png" ContentType="image/png"/>
</Types>
"""


class ProjectObject(NamedTuple):
    name: str
    mesh: trimesh.Trimesh
    filament: int


class Placement(NamedTuple):
    object_index: int
    x: float
    y: float


# ponytail: shelf packing in rows sorted by depth, without rotation, so mixed sizes leave gaps; upgrade to a max-rects packer or Bambu's arrange if parts need fewer plates.
def pack_plates(items: list[tuple[int, float, float]]) -> list[list[Placement]]:
    width_limit, depth_limit = (high - low for low, high in zip(USABLE_MIN_MM, USABLE_MAX_MM))
    shared = [item for item in items if item[1] <= width_limit and item[2] <= depth_limit]
    plates: list[list[Placement]] = []
    x = y = row_depth = 0.0
    for index, width, depth in sorted(shared, key=lambda item: item[2], reverse=True):
        if plates and x + width > width_limit:
            x, y, row_depth = 0.0, y + row_depth + SPACING_MM, 0.0
        if not plates or y + depth > depth_limit:
            plates.append([])
            x = y = row_depth = 0.0
        plates[-1].append(Placement(index, x + width / 2, y + depth / 2))
        x += width + SPACING_MM
        row_depth = max(row_depth, depth)
    return [__solo(item) for item in items if item not in shared] + [__centered(plate, items) for plate in plates]


def __solo(item: tuple[int, float, float]) -> list[Placement]:
    index, width, depth = item
    width_limit, depth_limit = BED_MM - SOLO_MIN_MM[0], BED_MM - SOLO_MIN_MM[1]
    if width > width_limit or depth > depth_limit:
        raise ValueError(f"Object {index} ({width:.0f} x {depth:.0f} mm) does not fit on the plate ({width_limit:.0f} x {depth_limit:.0f} mm)")
    return [Placement(index, (SOLO_MIN_MM[0] + BED_MM) / 2, (SOLO_MIN_MM[1] + BED_MM) / 2)]


def __centered(plate: list[Placement], items: list[tuple[int, float, float]]) -> list[Placement]:
    sizes = {index: (width, depth) for index, width, depth in items}
    right = max(place.x + sizes[place.object_index][0] / 2 for place in plate)
    back = max(place.y + sizes[place.object_index][1] / 2 for place in plate)
    dx = (USABLE_MIN_MM[0] + USABLE_MAX_MM[0] - right) / 2
    dy = (USABLE_MIN_MM[1] + USABLE_MAX_MM[1] - back) / 2
    return [Placement(place.object_index, place.x + dx, place.y + dy) for place in plate]


def plate_origin(plate_index: int, plate_count: int) -> tuple[float, float]:
    root = math.sqrt(plate_count)
    columns = round(root) + 1 if root > round(root) else round(root)
    row, column = divmod(plate_index, columns)
    return column * PLATE_STRIDE_MM, -row * PLATE_STRIDE_MM


def write_project(path: Path, objects: list[ProjectObject], plates: list[list[Placement]], colors: list[str], thumbnails: list[bytes]) -> None:
    settings = json.loads(SETTINGS_TEMPLATE.read_text(encoding="utf-8"))
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", __rels(["/" + MODEL_FILE]))
        archive.writestr("3D/_rels/3dmodel.model.rels", __rels([f"/{__object_file(index)}" for index in range(len(objects))]))
        archive.writestr(MODEL_FILE, __main_model(objects, plates, settings["version"]))
        for index, project_object in enumerate(objects):
            archive.writestr(__object_file(index), __mesh_model(index, project_object.mesh))
        archive.writestr(MODEL_SETTINGS_FILE, __model_settings(objects, plates))
        archive.writestr(SETTINGS_FILE, json.dumps(__project_settings(settings, colors), indent=4))
        for number, thumbnail in enumerate(thumbnails, start=1):
            archive.writestr(f"Metadata/plate_{number}.png", thumbnail)


def __object_file(index: int) -> str:
    return f"3D/Objects/object_{index + 1}.model"


def __mesh_id(index: int) -> int:
    return 2 * index + 1


def __object_id(index: int) -> int:
    return 2 * index + 2


def __rels(targets: list[str]) -> str:
    lines = "".join(f' <Relationship Target="{target}" Id="rel-{number}" Type="{MODEL_TYPE}"/>\n' for number, target in enumerate(targets, start=1))
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n{lines}</Relationships>\n'


class __Instance(NamedTuple):
    plate_index: int
    object_index: int
    instance_id: int
    x: float
    y: float


def __instances(plates: list[list[Placement]]) -> list[__Instance]:
    counters: dict[int, int] = {}
    instances = []
    for plate_index, plate in enumerate(plates):
        origin_x, origin_y = plate_origin(plate_index, len(plates))
        for place in plate:
            instance_id = counters.get(place.object_index, 0)
            counters[place.object_index] = instance_id + 1
            instances.append(__Instance(plate_index, place.object_index, instance_id, origin_x + place.x, origin_y + place.y))
    return instances


def __main_model(objects: list[ProjectObject], plates: list[list[Placement]], version: str) -> str:
    resources = "".join(
        f'  <object id="{__object_id(index)}" p:UUID="{__object_id(index):08x}-61cb-4c03-9d28-80fed5dfa1dc" type="model">\n'
        f'   <components>\n    <component p:path="/{__object_file(index)}" objectid="{__mesh_id(index)}" '
        f'p:UUID="{__mesh_id(index):04x}0000-b206-40ff-9872-83e8017abed1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n   </components>\n  </object>\n'
        for index in range(len(objects))
    )
    items = "".join(
        f'  <item objectid="{__object_id(instance.object_index)}" p:UUID="{number:08x}-b1ec-4553-aec9-835e5b724bb4" '
        f'transform="1 0 0 0 1 0 0 0 1 {instance.x:.4f} {instance.y:.4f} 0" printable="1"/>\n'
        for number, instance in enumerate(__instances(plates), start=1)
    )
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" {NAMESPACES}>\n'
        f' <metadata name="Application">BambuStudio-{version}</metadata>\n <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
        f' <resources>\n{resources} </resources>\n <build p:UUID="2c7c17d8-22b5-4d84-8835-1976022ea369">\n{items} </build>\n</model>\n'
    )


def __mesh_model(index: int, mesh: trimesh.Trimesh) -> str:
    vertices = "".join(f'<vertex x="{x:.3f}" y="{y:.3f}" z="{z:.3f}"/>\n' for x, y, z in mesh.vertices)
    triangles = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>\n' for a, b, c in mesh.faces)
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" {NAMESPACES}>\n'
        f' <metadata name="BambuStudio:3mfVersion">1</metadata>\n <resources>\n'
        f'  <object id="{__mesh_id(index)}" p:UUID="{__mesh_id(index):04x}0000-81cb-4c03-9d28-80fed5dfa1dc" type="model">\n'
        f'   <mesh>\n<vertices>\n{vertices}</vertices>\n<triangles>\n{triangles}</triangles>\n   </mesh>\n  </object>\n </resources>\n</model>\n'
    )


def __model_settings(objects: list[ProjectObject], plates: list[list[Placement]]) -> str:
    object_blocks = "".join(
        f'  <object id="{__object_id(index)}">\n'
        f'    <metadata key="name" value={quoteattr(project_object.name)}/>\n'
        f'    <metadata key="extruder" value="{project_object.filament}"/>\n'
        f'    <part id="{__mesh_id(index)}" subtype="normal_part">\n'
        f'      <metadata key="name" value={quoteattr(project_object.name)}/>\n'
        f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
        f'    </part>\n  </object>\n'
        for index, project_object in enumerate(objects)
    )
    instances = list(enumerate(__instances(plates), start=1000))
    plate_blocks = "".join(
        f'  <plate>\n    <metadata key="plater_id" value="{plate_index + 1}"/>\n    <metadata key="plater_name" value=""/>\n'
        f'    <metadata key="locked" value="false"/>\n    <metadata key="thumbnail_file" value="Metadata/plate_{plate_index + 1}.png"/>\n'
        + "".join(
            f'    <model_instance>\n      <metadata key="object_id" value="{__object_id(instance.object_index)}"/>\n'
            f'      <metadata key="instance_id" value="{instance.instance_id}"/>\n'
            f'      <metadata key="identify_id" value="{identify_id}"/>\n    </model_instance>\n'
            for identify_id, instance in instances if instance.plate_index == plate_index
        )
        + "  </plate>\n"
        for plate_index in range(len(plates))
    )
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<config>\n{object_blocks}{plate_blocks}</config>\n'


def __project_settings(settings: dict, colors: list[str]) -> dict:
    if len(colors) != len(settings["filament_colour"]):
        raise ValueError(f"{SETTINGS_TEMPLATE} has {len(settings['filament_colour'])} filaments, got {len(colors)} colors")
    return {**settings, "filament_colour": colors, "filament_multi_colour": colors}

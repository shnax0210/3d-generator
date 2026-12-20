import io
import math
from pathlib import Path

import pyvista as pv
import trimesh
from PIL import Image, ImageDraw, ImageFont

pv.OFF_SCREEN = True

WINDOW_PX = 800
PLATE_PX = 512
BED_COLOR = "#3A3A3A"
PLATE_VIEW = (0, -1, 1.2)
TILE_PX = 400
LABEL_PX = 40
MESH_COLOR = "lightgray"
BACKGROUND = "white"
VIEWS = {
    "front": (0, -1, 0),
    "left": (-1, 0, 0),
    "back": (0, 1, 0),
    "top": (-1, -1, 1),
}


def render_views(stl_path: Path, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    plotter = pv.Plotter(off_screen=True, window_size=(WINDOW_PX, WINDOW_PX))
    plotter.set_background(BACKGROUND)
    plotter.add_mesh(pv.read(stl_path), color=MESH_COLOR)
    paths = []
    for name, vector in VIEWS.items():
        plotter.view_vector(vector, viewup=(0, 0, 1))
        plotter.reset_camera()
        path = out_dir / f"{name}.png"
        plotter.screenshot(path)
        paths.append(path)
    plotter.close()
    return paths


def render_plate(meshes: list[tuple[trimesh.Trimesh, float, float, str]], bed_mm: float) -> bytes:
    plotter = pv.Plotter(off_screen=True, window_size=(PLATE_PX, PLATE_PX))
    plotter.set_background(BACKGROUND)
    plotter.add_mesh(pv.Plane(center=(bed_mm / 2, bed_mm / 2, 0), i_size=bed_mm, j_size=bed_mm), color=BED_COLOR)
    for mesh, x, y, color in meshes:
        plotter.add_mesh(pv.wrap(mesh).translate((x, y, 0), inplace=False), color=color)
    plotter.view_vector(PLATE_VIEW, viewup=(0, 0, 1))
    plotter.reset_camera()
    image = plotter.screenshot(return_img=True)
    plotter.close()
    buffer = io.BytesIO()
    Image.fromarray(image).save(buffer, "PNG")
    return buffer.getvalue()


def __tile(label: str, image_path: Path, font: ImageFont.FreeTypeFont) -> Image.Image:
    tile = Image.new("RGB", (TILE_PX, TILE_PX + LABEL_PX), BACKGROUND)
    image = Image.open(image_path).convert("RGB")
    image.thumbnail((TILE_PX, TILE_PX))
    tile.paste(image, ((TILE_PX - image.width) // 2, 0))
    ImageDraw.Draw(tile).text((TILE_PX // 2, TILE_PX + LABEL_PX // 2), label, fill="black", font=font, anchor="mm")
    return tile


def render_overview(images: list[tuple[str, Path]], out_path: Path) -> None:
    font = ImageFont.load_default(size=LABEL_PX // 2)
    columns = math.ceil(math.sqrt(len(images)))
    rows = math.ceil(len(images) / columns)
    sheet = Image.new("RGB", (columns * TILE_PX, rows * (TILE_PX + LABEL_PX)), BACKGROUND)
    for index, (label, path) in enumerate(images):
        row, column = divmod(index, columns)
        sheet.paste(__tile(label, path, font), (column * TILE_PX, row * (TILE_PX + LABEL_PX)))
    sheet.save(out_path)

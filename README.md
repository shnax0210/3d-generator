# 3d-generator

Turns one scene image into quality-checked, single-color, print-ready STL files and a Bambu Studio project of a 3D-printable playset for an Etsy digital listing: one large base landscape plus loose figures and accessories.

# Set up

1. Clone the repository.
2. Install [uv](https://docs.astral.sh/uv/).
3. Run `uv sync` in the project root.
4. Install [Claude Code](https://docs.claude.com/en/docs/claude-code) and log in with `claude` and then `/login`. The pipeline runs it headless (`claude -p`) to plan the parts and to review the models. To use another compatible command, set the env var `AI_COMMAND`. For example, for CodeMie log in with `codemie profile login --url https://codemie.lab.epam.com/code-assistant-api` and run the pipeline with `AI_COMMAND=codemie-claude`.
5. Log in to Tripo Studio once:

```
uv run scripts/tripo_tools.py
```

The script opens the browser for the Tripo OAuth sign-in, stores the tokens for the next runs, and saves the live Tripo tool schemas to `docs/tripo-tools.json`. It is read-only and costs no credits. If the sign-in fails with `No CSRF value available in the session cookie`, close all other Tripo sign-in tabs and run the script again: Tripo keeps only one sign-in cookie per browser.

6. Start Chrome with remote debugging and log in to [Tripo Studio](https://studio.tripo3d.ai) in it. Step 3 generates the reference images with the Tripo Studio image generator (Nano Banana 2) through this browser:

```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/.chrome-debug"
```

The Tripo steps spend the credits of your Tripo Studio account. An HD model costs about 45 credits, and the image steps (split, upscale, views) add more. The Tripo MCP does not show the cost, so check the balance in Tripo Studio.

# Run the pipeline

```
uv run scripts/run_pipeline.py --scene data/examples/input1.jpg --name frosty-falls
```

Options:

- `--name`: product name, a slug of lowercase letters, digits, and dashes. The product folder is `data/products/<name>`.
- `--scene`: scene image. Required only on the first run of a product.
- `--review`: comma-separated reviews, `plan`, `references`, `views`, `models`, or `all`. After each named step, the command prints the files to check and waits for Enter.
- `--from` / `--to`: first and last step to run, by step name (`plan`, `references`, `views`, `models`, `prepare`, `check`, `review`, `package`). All steps by default.

Without `--review`, all steps run without stops and automatic checks replace the human reviews: a part that fails the mesh check (step 7) or the AI review (step 8) gets status `REJECTED`, and step 9 leaves it out of the package. At the end, the command prints the packaged parts, the rejected parts with the reasons, the zip files, and the 3MF.

While the command waits for Enter, you can:

- edit `product.json`, for example set the `status` of a part to `DECLINED` to drop it,
- replace a file, for example `reference.png` of a part,
- redo one part in another terminal with its step script, for example `uv run scripts/pipeline/05_generate_models.py -i data/products/frosty-falls -p reindeer -rd`.

The next step reloads `product.json`. The steps skip work that is already done, so a re-run after a failure or a stop continues where it stopped and spends no credits on finished parts. Use `--to views` to stop, review at your own pace, and continue later with `--from models`.

# Product data

Every product has a folder in `data/products`:

```
data/products/frosty-falls/
    product.json
    scene.jpg
    overview.png
    package/
        frosty-falls-1.zip
        frosty-falls.3mf
    parts/
        reindeer/
            crop.png
            reference.png
            views/front.png, left.png, back.png, right.png
            raw.glb
            model.stl
            renders/front.png, left.png, back.png, top.png
```

Paths of part files in `product.json` are relative to the part folder. Other paths are relative to the product folder.

```json
{
    "name": "frosty-falls",
    "scene": "scene.jpg",
    "parts": [
        {
            "id": "reindeer",
            "name": "Reindeer",
            "description": "standing adult reindeer with antlers",
            "kind": "figure",
            "count": 2,
            "bbox": [0.74, 0.48, 0.82, 0.62],
            "targetSizeMm": 50,
            "color": "brown",
            "status": "APPROVED",
            "crop": "crop.png",
            "reference": {"file": "reference.png"},
            "views": {"taskId": "...", "idempotencyKey": "...", "files": {"front": "views/front.png"}},
            "model": {"taskId": "...", "idempotencyKey": "...", "raw": "raw.glb", "stl": "model.stl"},
            "check": {"watertight": true, "bodies": 1, "minWallP5Mm": 1.6, "overhangPct": 12.0, "passed": true, "failures": []},
            "renders": ["renders/front.png"],
            "review": {"verdict": "APPROVED", "notes": "..."}
        }
    ],
    "overview": "overview.png",
    "package": {"files": ["package/frosty-falls-1.zip"], "parts": ["reindeer"]},
    "project3mf": {"file": "package/frosty-falls.3mf", "plates": [["reindeer", "reindeer"]]}
}
```

- `kind`: `base` (the landscape the figures stand on), `figure` (animals, people), or `accessory` (sled, tree).
- `count`: how many copies the buyer prints. The STL is stored once, as `<id>_x<count>.stl` in the zip.
- `bbox`: `[x0, y0, x1, y1]` of the part in the scene, as fractions of the image size from the top-left corner.
- `targetSizeMm`: the longest side of the printed part in mm. Figures are 40 to 60 mm, because buyers of similar playsets complain about small animals.
- `color`: the filament color of the part in the 3MF, one of `white`, `black`, `gray`, `brown`, `beige`, `red`, `green`, `blue`.
- `status`: `UNSET`, `APPROVED`, `DECLINED` (removed by a human, never processed again), or `REJECTED` (failed an automatic check, the reason is in `rejectReason`).

# Run single steps

Every step has its own script in `scripts/pipeline`. The scripts of steps 2 to 9 take the same options:

- `-i` / `--input`: path to the product folder, the last changed folder in `data/products` by default.
- `-p` / `--part`: one or more part ids, all parts by default. Named `REJECTED` parts are processed too, so you can redo a rejected part.
- `-rd` / `--redo`: redo the work that is already done, overwriting the files and the fields of `product.json`. For the Tripo steps, this submits new paid jobs.

All steps skip parts with status `DECLINED`, and parts with status `REJECTED` unless they are named with `-p`.

## 1. Create product

Copies the scene image into a new product folder and writes `product.json` with an empty `parts` list. If the product exists with the same scene, it does nothing.

```
uv run scripts/pipeline/01_create_product.py --scene data/examples/input1.jpg --name frosty-falls
```

- Input: the scene image.
- Output: `scene.<ext>`, `product.json`.

## 2. Plan parts

Claude looks at the scene image and lists the parts with the prompt `prompts/plan_parts.md`: one base with the terrain only, plus 6 to 13 loose pieces (figures, houses, trees and other freestanding objects), identical pieces as one part with `count`. The result is validated, and an invalid answer stops the step. Then Claude picks the filament `color` of each part from the palette with the prompt `prompts/pick_colors.md`.

```
uv run scripts/pipeline/02_plan_parts.py -i data/products/frosty-falls
```

- Input: `scene.<ext>`.
- Output: `parts` in `product.json`.
- Optional review `plan`: edit the parts list, for example fix a `bbox`, a `targetSizeMm` or a `color`, remove a part, or set it to `DECLINED`.

## 3. Make references

For every part without a reference, the step first crops the part from the scene by its `bbox` with a small margin to `crop.png`. It always crops again, so a `bbox` that you fixed in the `plan` review is used. Then an image model redraws the crop as one clean front view: only this object, centered, on a plain white background, in a chunky printable toy style on a small flat base. The prompt is `prompts/reference_image.md`. For the base, the prompt `prompts/base_image.md` removes all loose parts from the landscape, so the base is empty terrain. The image task id is stored in `product.json` before the step waits, so an interrupted run continues with the same task.

The env var `REFERENCE_BACKEND` selects the backend:

- `studio` (default): Tripo Studio image generation (Nano Banana 2) through the logged-in Chrome on port 9222. It uses the private web API of Tripo Studio, which can change without notice.
- `split`: Tripo MCP `tripo_split_image` and `tripo_upscale_image` on the crop. It needs no browser, but it keeps neighbors in the image and cannot empty the base.

```
uv run scripts/pipeline/03_make_references.py -i data/products/frosty-falls
```

- Input: `scene.<ext>`, `bbox`, and for the base the names of all loose parts.
- Output: `crop.png`, `reference.png`.
- Optional review `references`: replace a `reference.png` with a better image, or decline the part. The step never overwrites an existing `reference.png` without `-rd`, also when `product.json` does not list it yet.

## 4. Generate views

Tripo generates the front, left, back, and right views of the part from the reference (`tripo_generate_multiview_images`).

```
uv run scripts/pipeline/04_generate_views.py -i data/products/frosty-falls
```

- Input: `reference.png`.
- Output: `views/*.png`.
- Optional review `views`: check that the views show the same object, redo or decline a part.

## 5. Generate models

Tripo generates an untextured HD model from the 4 views (`tripo_multiview_to_model`) with the face budget of the part kind (200k for figures and accessories, 700k for the base). The step exports it as STL, because Tripo GLB exports are meshopt-compressed, and stores it as `raw.glb`. The task ids and the idempotency keys are stored in `product.json` before the step waits for a result, so an interrupted run continues with the same paid job.

```
uv run scripts/pipeline/05_generate_models.py -i data/products/frosty-falls
```

- Input: `views/*.png`.
- Output: `raw.glb`.

## 6. Prepare models

Turns the mesh Z-up with the front to -Y, repairs it to one watertight body, cuts a flat bottom, decimates it to the face budget if it has more faces, and scales the longest side to `targetSizeMm`. If the decimation breaks the mesh, the step keeps all faces. A part that cannot be repaired gets status `REJECTED`.

```
uv run scripts/pipeline/06_prepare_models.py -i data/products/frosty-falls
```

- Input: `raw.glb`.
- Output: `model.stl` (binary STL in mm).

## 7. Check models

Measures every model for FDM printing with a 0.4 mm nozzle and renders 4 views. A part fails when the mesh is not watertight, has more than one body, has walls thinner than 1.2 mm (5th percentile, inward ray casting), or stands on less than 20 mm². The overhang percentage (faces steeper than 45° downward) is reported only. A failing part gets status `REJECTED`. The step also writes `overview.png` with all parts.

```
uv run scripts/pipeline/07_check_models.py -i data/products/frosty-falls
```

- Input: `model.stl`.
- Output: `check` in `product.json`, `renders/*.png`, `overview.png`.

## 8. Review models

Claude compares the renders with the reference image with the prompt `prompts/review_models.md` and returns `APPROVED` or `REJECTED` with notes. A rejected part gets status `REJECTED`.

```
uv run scripts/pipeline/08_review_models.py -i data/products/frosty-falls
```

- Input: `reference.png` (or `crop.png`), `renders/*.png`.
- Output: `review` and `status` in `product.json`.
- Optional review `models`: look at `overview.png` and the renders, approve (`APPROVED`), decline (`DECLINED`), or redo a part.

## 9. Package product

First, the step zips the STL files of all parts that are not `DECLINED` or `REJECTED` into at most 5 zips under 20 MB each (the Etsy limit for digital files). It stops with an error if the parts do not fit.

Then it writes one Bambu Studio project `package/<name>.3mf` with the same parts, ready to print on a Bambu Lab P1S or X1 (256 x 256 mm bed):

- Plates: the base alone on plate 1, then the other parts with all their copies (`count`), one color per plate so the printer never changes the filament during a plate. A color with many parts continues on the next plate.
- Filaments: one Bambu PLA Basic filament per palette color (`white`, `black`, `gray`, `brown`, `beige`, `red`, `green`, `blue`); every part prints with the filament of its `color`.
- Print settings: `templates/bambu_project_settings.json`, the full settings of Bambu Studio for a P1S 0.4 nozzle with `0.20mm Standard @BBL X1C`, tree supports, and 15 % infill. Bambu Studio fills missing settings with generic defaults instead of the printer presets, so the template has all of them.
- Meshes: simplified with a tolerance of 0.05 mm (finer if the result is not watertight), so the file stays far below 20 MB while the STL zips keep the full detail. The copies of a part share one mesh.
- Plate thumbnails: rendered with pyvista.

If a part has no `color`, the step asks Claude for it first with the prompt `prompts/pick_colors.md` and saves it to `product.json`. With `-rd`, it picks the colors again for the parts in `-p` (all parts by default).

```
uv run scripts/pipeline/09_package_product.py -i data/products/frosty-falls
```

- Input: `model.stl` and `color` of every packaged part.
- Output: `package/<name>-<n>.zip`, `package/<name>.3mf`, `package` and `project3mf` in `product.json` (zip files, packaged part ids, 3MF file and part ids per plate).

To check the project, open it in Bambu Studio (File > Open Project) and slice all plates, or run the Bambu Studio CLI:

```bash
/Applications/BambuStudio.app/Contents/MacOS/BambuStudio --slice 0 --outputdir /tmp/slice data/products/frosty-falls/package/frosty-falls.3mf
```

Print the summary of a product again at any time:

```
uv run scripts/summary.py -i data/products/frosty-falls
```

# Known limitations

- Step 3 depends on the private web API of Tripo Studio and a logged-in Chrome. If it breaks, use `REFERENCE_BACKEND=split`, or put your own `reference.png` files in place during the `references` review.
- The image model can simplify objects (for example, a boat loses its cabin). Check the references in the `references` review.
- A Tripo task that fails stops the run with an error. Run the command again to continue, or redo the part with `-rd`.
- The 3MF is for Bambu Lab P1S and X1 printers. For another printer, the buyer selects it in Bambu Studio. OrcaSlicer is not tested.
- The plate packing is simple rows without rotation, so some plates have free space.

# Project structure

- `scripts/pipeline/NN_*.py`: one script per step. `scripts/run_pipeline.py`, `scripts/summary.py` and `scripts/tripo_tools.py` are not steps.
- `src/three_d_generator/`:
  - `paths.py`: the project folders (`prompts`, `templates`, `data/products`), so the scripts work from any folder.
  - `cli.py`: the common options of the step scripts.
  - `product/`: the part rules (`model.py`) and the read and write of `product.json` (`store.py`).
  - `integrations/`: the AI command, the Tripo MCP, Tripo Studio, and file downloads.
  - `mesh/`: mesh repair, checks, and renders.
  - `packaging/`: the Bambu Studio 3MF writer.
  - `pipeline/`: the steps (`steps/`), the step order and the reviews (`runner.py`), and the summary.

The dependencies go in one direction: `pipeline` uses `product`, `integrations`, `mesh` and `packaging`. These subpackages never use `pipeline`, and `mesh` and `packaging` do not use `product`.

# Tests

```
uv run tests/test_mesh.py
uv run tests/test_package.py
uv run tests/test_package_3mf.py
uv run tests/test_scripts.py
```

`tests/test_scripts.py` runs every script with `--help`, to find broken imports.

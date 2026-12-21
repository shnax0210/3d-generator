# 3d-generator

Turns one scene image into quality-checked, single-color, print-ready STL files and a Bambu Studio project of a 3D-printable playset for an Etsy digital listing: one large base landscape plus loose figures and accessories.

# Set up

1. Clone the repository.
2. Install [uv](https://docs.astral.sh/uv/).
3. Run `uv sync` in the project root.
4. Install the [Codex CLI](https://developers.openai.com/codex/cli) and log in with `codex login`. The pipeline runs it headless (`codex exec`) to plan the parts, to pick the colors, to make the reference images with its built-in image generation, and to review the models. On a ChatGPT plan, this costs nothing extra.
5. Log in to Tripo Studio once:

```
uv run scripts/tripo_tools.py
```

The script opens the browser for the Tripo OAuth sign-in, stores the tokens for the next runs, and saves the live Tripo tool schemas to `docs/tripo-tools.json`. It is read-only and costs no credits. If the sign-in fails with `No CSRF value available in the session cookie`, close all other Tripo sign-in tabs and run the script again: Tripo keeps only one sign-in cookie per browser.

Step 4 spends Tripo Studio credits. Each part uses one paid HD model task. A redo with `-rd` submits a new task. The cost can vary with the settings. Check the price and balance in Tripo Studio.

# Run the pipeline

```
uv run scripts/run_pipeline.py --scene data/examples/input1.jpg --name frosty-falls
```

Options:

- `--name`: product name, a slug of lowercase letters, digits, and dashes. The product folder is `data/products/<name>`.
- `--scene`: scene image. Required only on the first run of a product.
- `--review`: comma-separated reviews, `plan`, `references`, `models`, or `all`. After each named step, the command prints the files to check and waits for Enter.
- `--from` / `--to`: first and last step to run, by step name (`plan`, `references`, `models`, `prepare`, `check`, `review`, `package`). All steps by default.

Without `--review`, all steps run without stops and automatic checks replace the human reviews: a part that fails the mesh check (step 6) or the AI review (step 7) gets status `REJECTED`, and step 8 leaves it out of the package. At the end, the command prints the packaged parts, the rejected parts with the reasons, the zip files, and the 3MF.

While the command waits for Enter, you can:

- edit `product.json`, for example set the `status` of a part to `DECLINED` to drop it,
- replace a file, for example `reference.png` of a part,
- redo one part in another terminal with its step script, for example `uv run scripts/pipeline/04_generate_models.py -i data/products/frosty-falls -p reindeer -rd`.

The next step reloads `product.json`. The steps skip work that is already done, so a re-run after a failure or a stop continues where it stopped and spends no credits on finished parts. Use `--to references` to stop, review at your own pace, and continue later with `--from models`.

# Run the web app

```
uv run scripts/web_app.py
```

Open http://127.0.0.1:8000. Use `--port` to select another port. The app runs only on your computer and has one user.

In the app, you can:

- create a product from a scene image,
- select objects in **Scene** to add, remove or restore parts,
- run the steps with the same `from`, `to`, and review options as `run_pipeline.py`, and see the log,
- click a part or press Enter on its card to expand the steps. Edit the fields and select **Save changes**. Uploading a reference replaces the image immediately.

## Select parts

Open **Select parts** in **Scene**. To start with automatic selections, run **Plan** first. Plan skips a product that already has parts.

- Drag a box around one object. To use the keyboard, select **+ Add part** and enter the four bounds. Enter a name, select the kind and color, then select **Add part**. The app saves the crop and estimates the size from the box. Check **Size (mm)** in **Prepare**. For identical objects, set **Count** in **Package**.
- Select a numbered box to find the part in the list. **Remove** sets its status to `DECLINED` and keeps its files. **Restore** returns it to its previous status. You can select up to 14 parts, including at most one base.

Each action saves immediately. Run **Package** again to update existing downloads.

## Edit a part

**Redo** runs just the selected step. **Redo from here** runs that step and all later steps in order through Package. For example, starting at Prepare runs Prepare, Check, Review and Package. The app asks for confirmation before a run that includes the paid Models step. A run started during a review returns to that review when it finishes.

| Step | Part settings and actions |
| --- | --- |
| Plan | Edit or regenerate the name and description of this part from the scene. Edit the bounds and select **Redo crop** to save only the bounds and refresh the crop. **Save changes** also refreshes the crop when the bounds change. |
| References | Set the image prompt. Generate or upload a reference. |
| Models | Use the image from References. Set the Tripo HD version, geometry quality and face limit. Confirm the paid job to generate a new model. |
| Prepare | Set the longest side in mm. Prepare, view or download the STL. |
| Check | Set the minimum wall thickness in mm. Inspect the measurements and renders. |
| Review | Edit the review prompt or set the status manually. Keep the JSON output instructions in the prompt. |
| Package | Set the count and filament color. Both actions rebuild the files for all eligible parts with the saved colors. |

Prompt edits apply only to the selected part. **Use default** restores a reference or review template when you save. Reference prompts can include `{name}`, `{kind}`, `{description}`, `{targetSizeMm}` and `{loose_parts}`.

The app runs each step as its step script in a subprocess, so the steps behave the same as in the terminal. The app runs only one step at a time. While a step runs, the app does not accept edits.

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
            "relativeSize": 0.2,
            "targetSizeMm": 47,
            "color": "brown",
            "status": "APPROVED",
            "crop": "crop.png",
            "reference": {"file": "reference.png"},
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
- `relativeSize`: the real longest side of one copy divided by the real longest side of the base. Plan corrects for depth. For manual selections, the app divides the longest side of the box by the longest side of the scene image. The base has 1.
- `targetSizeMm`: the longest side of the printed part in mm, calculated from `relativeSize`. The base is 92 % of the 256 mm bed, which is 235 mm. A loose part is 235 mm x `relativeSize`, rounded and clamped to 10 to 60 mm: the minimum keeps small props printable, and the maximum keeps a part on a shared plate.
- `color`: the filament color of the part in the 3MF, one of `white`, `black`, `gray`, `brown`, `beige`, `red`, `green`, `blue` (light ice blue).
- `referencePrompt` and `reviewPrompt` optionally override the prompt files for this part.
- `modelVersion` selects HD `v3.5-20261108` (default) or `v3.1-20260211`. `geometryQuality` selects `standard` (default) or `detailed`.
- `faceLimit` overrides the face budget for generation and STL preparation. The minimum is 500. HD v3.5 accepts up to 2 million standard or 5 million detailed faces. HD v3.1 accepts up to 1 million standard or 2 million detailed faces.
- `minWallMm` optionally overrides the default wall thickness threshold of 1.2 mm.
- `status`: `UNSET`, `APPROVED`, `DECLINED` (removed by a human, never processed again), or `REJECTED` (failed an automatic check, the reason is in `rejectReason`).

# Run single steps

Every step has its own script in `scripts/pipeline`. The scripts of steps 2 to 8 take the same options:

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

With `-p <id> -rd`, the planner uses `prompts/replan_part.md` to update only the name and description of each selected part. Without a part selection, the planner processes the whole scene.

Codex looks at the scene image and lists the parts with the prompt `prompts/plan_parts.md`:

- One base. It includes the terrain and all structures that are molded into the landscape: buildings, igloos, trees, slides, stairs, bridges, platforms, caves and ice floes.
- 6 to 13 loose parts: only movable play pieces, that is, figures and small props (for example snowballs, bones and flakes, also when they lie flat). Identical pieces are one part with `count`.
- A figure that rides a vehicle is one part with the vehicle. If the same figure also stands alone in the scene, the vehicle is a separate, empty part.
- `relativeSize` of each part, measured against the width of the base at the same depth.

The result is validated, and an invalid answer stops the step. The step calculates `targetSizeMm` from `relativeSize`. Then Codex picks the filament `color` of each part from the palette with the prompt `prompts/pick_colors.md`.

```
uv run scripts/pipeline/02_plan_parts.py -i data/products/frosty-falls
```

- Input: `scene.<ext>`.
- Output: `parts` in `product.json` and `crop.png` for each part.
- Optional review `plan`: edit the parts list, for example fix a `bbox`, a `targetSizeMm` or a `color`, remove a part, or set it to `DECLINED`.

## 3. Make references

For every part without a reference, the step first crops the part from the scene by its `bbox` with a small margin to `crop.png`. It always crops again, so a `bbox` that you fixed in the `plan` review is used. Then the Codex image generation redraws the crop as one clean square view with the prompt `prompts/reference_image.md`:

- Only this object, centered, on a plain white background, in a chunky printable toy style.
- A bit of natural surface detail in shallow relief that fits the material, such as fur tufts, feathers and wood grain. The detail only changes the surface: the form, proportions and size stay the same. A smooth object, such as a ball, gets no detail.
- No stand, pedestal, disc or ground plate, unless the object has one in the scene. The object stands on its own feet or bottom.
- A level camera at the mid-height of the object, turned approximately 30 degrees from the front, so one image shows the depth.
- An object that lies flat in the scene or in its description (for example a snowflake) is shown upright on its edge, turned so the image shows its thickness. Step 5 lays it flat again.

For the base, the prompt `prompts/base_image.md` removes all loose parts from the landscape, so the base is empty terrain in a 4:3 landscape image. The base keeps the elevated scene angle, because a level view hides the layout. Caves, arches and tunnels stay if their walls are thick. The base gets surface detail too, such as rock facets and ice cracks, with the same layout. Each image takes approximately 45 seconds. The step saves `product.json` after each part, so an interrupted run continues with the next part.

```
uv run scripts/pipeline/03_make_references.py -i data/products/frosty-falls
```

- Input: `scene.<ext>`, `bbox`, and for the base the names of all loose parts.
- Output: `crop.png`, `reference.png`.
- Optional review `references`: replace a `reference.png` with a better image, or decline the part. The step never overwrites an existing `reference.png` without `-rd`, also when `product.json` does not list it yet.

## 4. Generate models

Tripo generates an untextured HD model from a reference image (`tripo_image_to_model`). The default face limit is 200,000 for figures and accessories and 700,000 for the base. The step exports the model as STL because Tripo GLB exports use meshopt compression. It stores the result as `raw.glb`.

The pipeline saves the generation settings in `model.settings` with the task ids and idempotency keys. An interrupted run resumes the same paid job. Changes to the part settings apply to the next new job.

```
uv run scripts/pipeline/04_generate_models.py -i data/products/frosty-falls
```

- Input: `reference.png`.
- Output: `raw.glb`.

## 5. Prepare models

Turns the mesh Z-up with the front to -Y, repairs it to one watertight body, lays a flat object flat (if the thinnest side is horizontal and less than 35 % of the longest side, the step turns it to Z), cuts a flat bottom, decimates it to the face budget if it has more faces, and scales the longest side to `targetSizeMm`. If the decimation breaks the mesh, the step keeps all faces. A part that cannot be repaired gets status `REJECTED`.

```
uv run scripts/pipeline/05_prepare_models.py -i data/products/frosty-falls
```

- Input: `raw.glb`.
- Output: `model.stl` (binary STL in mm).

## 6. Check models

Measures every model for FDM printing with a 0.4 mm nozzle and renders 4 views. A part fails when the mesh is not watertight, has more than one body, has walls thinner than 1.2 mm (5th percentile, inward ray casting), or stands on a contact area less than 20 mm² or 2 % of its XY footprint, whichever is smaller. The footprint rule lets small round props, such as a 10 mm ball, pass. The overhang percentage (faces steeper than 45° downward) is reported only. A failing part gets status `REJECTED`. The step also writes `overview.png` with all parts.

```
uv run scripts/pipeline/06_check_models.py -i data/products/frosty-falls
```

- Input: `model.stl`.
- Output: `check` in `product.json`, `renders/*.png`, `overview.png`.

## 7. Review models

Codex compares the renders with the reference image. It uses `prompts/review_models.md` by default and returns `APPROVED` or `REJECTED` with notes. A rejected part gets status `REJECTED`.

```
uv run scripts/pipeline/07_review_models.py -i data/products/frosty-falls
```

- Input: `renders/*.png` and `reference.png` (or `crop.png`).
- Output: `review` and `status` in `product.json`.
- Optional review `models`: look at `overview.png` and the renders, approve (`APPROVED`), decline (`DECLINED`), or redo a part.

## 8. Package product

First, the step zips the STL files of all parts that are not `DECLINED` or `REJECTED` into at most 5 zips under 20 MB each (the Etsy limit for digital files). It stops with an error if the parts do not fit.

Then it writes one Bambu Studio project `package/<name>.3mf` with the same parts, ready to print on a Bambu Lab P1S or X1 (256 x 256 mm bed):

- Plates: the base alone on plate 1, then the other parts with all their copies (`count`), one color per plate so the printer never changes the filament during a plate. A color with many parts continues on the next plate. Shared plates keep free margins for brims and the front-left exclusion area of the bed. An object that is too large for these margins, such as the 235 mm base, goes alone on a plate and uses the full bed depth to the right of the exclusion area.
- Filaments: one Bambu PLA Basic filament per palette color (`white`, `black`, `gray`, `brown`, `beige`, `red`, `green`, `blue` (light ice blue)); every part prints with the filament of its `color`.
- Print settings: `templates/bambu_project_settings.json`, the full settings of Bambu Studio for a P1S 0.4 nozzle with `0.20mm Standard @BBL X1C`, tree supports, and 15 % infill. Bambu Studio fills missing settings with generic defaults instead of the printer presets, so the template has all of them.
- Meshes: simplified with the finest tolerance from 0.002 mm to 0.05 mm at which the 3MF has no more than 1.8M faces in total (a finer tolerance if the result is not watertight). Thus the file stays below the Etsy limit. The STL zips keep the full detail. The copies of a part share one mesh.
- Plate thumbnails: rendered with pyvista.

If a part has no `color`, the step asks Codex for it first with the prompt `prompts/pick_colors.md` and saves it to `product.json`. With `-rd`, it picks the colors again for the parts in `-p` (all parts by default).

```
uv run scripts/pipeline/08_package_product.py -i data/products/frosty-falls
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

- The image model can simplify objects (for example, a boat loses its cabin). Check the references in the `references` review.
- The AI measures `relativeSize` and `bbox` by eye, so the values change between runs, mostly for small and overlapping objects. Check `targetSizeMm` and the crops in the `plan` and `references` reviews.
- A Tripo task that fails stops the run with an error. Run the command again to continue, or redo the part with `-rd`.
- The 3MF is for Bambu Lab P1S and X1 printers. For another printer, the buyer selects it in Bambu Studio. OrcaSlicer is not tested.
- The plate packing is simple rows without rotation, so some plates have free space.

# Project structure

- `scripts/pipeline/NN_*.py`: one script per step. `scripts/run_pipeline.py`, `scripts/web_app.py`, `scripts/summary.py` and `scripts/tripo_tools.py` are not steps.
- `src/three_d_generator/`:
  - `paths.py`: the project folders (`prompts`, `templates`, `data/products`), so the scripts work from any folder.
  - `cli.py`: the common options of the step scripts.
  - `product/`: the part rules (`model.py`) and the read and write of `product.json` (`store.py`).
  - `integrations/`: the Codex CLI, the Tripo MCP, and file downloads.
  - `mesh/`: mesh repair, checks, and renders.
  - `packaging/`: the Bambu Studio 3MF writer.
  - `pipeline/`: the steps (`steps/`), the step order and the reviews (`runner.py`), and the summary.
  - `web/`: the web app: the API (`app.py`), the step subprocesses and the review stops (`jobs.py`), and the page (`static/`).

The dependencies go in one direction: `web` uses `pipeline` and `product`, and `pipeline` uses `product`, `integrations`, `mesh` and `packaging`. These subpackages never use `web` or `pipeline`, and `mesh` and `packaging` do not use `product`.

# Tests

```
uv run tests/test_mesh.py
uv run tests/test_models.py
uv run tests/test_package.py
uv run tests/test_package_3mf.py
uv run tests/test_plan.py
uv run tests/test_scripts.py
uv run tests/test_web.py
uv run tests/test_ai.py
```

`tests/test_scripts.py` runs every script with `--help`, to find broken imports. `tests/test_web.py` runs the API with fake step commands. `tests/test_ai.py` sends one live request to Codex.

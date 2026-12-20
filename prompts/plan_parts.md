# Plan the parts of a 3D-printable playset

The image shows a toy playset scene. We sell it as a digital download of STL files. The buyer prints each part on an FDM printer in one color with a 0.4 mm nozzle. We make one 3D model for each part. Each model costs money, so plan only the necessary parts.

## Rules

- Make exactly 1 part of kind `base`: the large landscape that the other parts stand on.
- Make 6 to 13 loose parts of kind `figure` (animals, people) or `accessory` (vehicles, buildings, trees, props). The maximum is 14 parts in total, including the base.
- Freestanding objects that stand on the landscape, such as trees, houses, signs and boats, are loose parts, so the buyer can place them freely. Only terrain stays in the base: ground, water, ice, hills, rocks, cliffs, bridges and paths.
- Objects with the same shape are ONE part with `count` set to the number of copies (for example, two identical penguins are one part with `count` 2). The print has one color, so objects that are different only in color are also one part.
- Never split one object into several parts. A person who sits in a sled is one part. An owl on a tree stump is one part.
- Every part must stand alone and be printable in one color: chunky shapes, no thin or fragile features.
- Do not make parts for tiny or flat details that cannot stand alone (snowflakes, footprints, ice floes, paths, small stones). Merge them and other small clutter into the base.
- If there are more candidate objects than the maximum, keep the figures and the objects with the most play value. Merge the remaining objects into the base or skip them.

## Fields of each part

- `id`: unique lowercase slug, for example `husky` or `red-house`.
- `name`: short human name, for example `Husky`.
- `description`: a visual description of this object alone. We use it to generate a clean reference image of the object. Give the shape, the pose, the colors, and the features that make it different. Do not mention the scene or the other objects. For the base: describe only the terrain that stays in the base, and never mention the loose parts.
- `kind`: `base`, `figure` or `accessory`.
- `count`: how many copies the buyer prints (1 or more).
- `bbox`: `[x0, y0, x1, y1]` as fractions (0 to 1) of the image width and height. The origin is the top-left corner. Make the box tight around the object. For a part with `count` above 1, use the copy that is the most visible, and make sure the box shows only that one copy: if the copies overlap, take the copy in front and keep the box tight around it. For the base: the full landscape area.
- `targetSizeMm`: the longest side of the printed part in mm. Figures: 40 to 60. Accessories: 20 to 50. Base: 180 to 220. Keep the relative sizes of the scene within these ranges.

## Output

Return ONLY one JSON object, with no other text:

{"parts": [{"id": "reindeer", "name": "Reindeer", "description": "standing adult reindeer with large antlers, brown body, white chest and belly", "kind": "figure", "count": 2, "bbox": [0.74, 0.48, 0.82, 0.62], "targetSizeMm": 50}]}

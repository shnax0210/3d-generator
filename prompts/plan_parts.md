# Plan the parts of a 3D-printable playset

The image shows a toy playset scene. We sell it as a digital download of STL files. The buyer prints each part on an FDM printer in one color with a 0.4 mm nozzle. We make one 3D model for each part. Each model costs money, so plan only the necessary parts.

## Rules

- Make exactly 1 part of kind `base`: the large landscape that the other parts stand on.
- Make 6 to 13 loose parts of kind `figure` (animals, people) or `accessory` (vehicles such as sleds, and small props such as snowballs, bones and flakes). The maximum is 14 parts in total, including the base.
- Loose parts are only movable play pieces: figures and small props. Structures that are molded into the landscape stay in the base: ground, water, ice, ice floes, hills, rocks, cliffs, caves, buildings, igloos, trees, slides, stairs, bridges and platforms.
- Objects with the same shape are ONE part with `count` set to the number of copies (for example, two identical penguins are one part with `count` 2). The print has one color, so objects that are different only in color are also one part.
- Never split one object into several parts. An owl on a tree stump is one part. A figure that rides a vehicle (for example a sled or a boat) is one part with the vehicle, but only if no copy of this figure stands alone in another place in the scene. If such a copy exists, make the vehicle a separate, empty accessory part, and count the rider as a copy of the figure.
- Count all the visible copies, also the copies that are partly hidden. Count only loose copies: a shape that is molded into the base is not a copy.
- Every part must be printable alone in one color: chunky shapes, no thin or fragile features.
- Small props that are separate objects, such as snowballs, fish bones and flakes, are loose parts, also when they lie flat. Ice floes, footprints, paths, cracks and other flat parts of the terrain stay in the base.
- If there are more candidate objects than the maximum, keep the figures and the objects with the most play value. Merge the remaining objects into the base or skip them.

## Fields of each part

- `id`: unique lowercase slug, for example `husky` or `red-house`.
- `name`: short human name, for example `Husky`.
- `description`: a visual description of this object alone. We use it to generate a clean reference image of the object. Give the shape, the pose, the colors, and the features that make it different. Do not mention the scene or the other objects. For the base: describe only the terrain and the structures that stay in the base, and never mention the loose parts.
- `kind`: `base`, `figure` or `accessory`.
- `count`: how many copies the buyer prints (1 or more).
- `bbox`: `[x0, y0, x1, y1]` as fractions (0 to 1) of the image width and height. The origin is the top-left corner. Make the box tight around the object. For a part with `count` above 1, use the copy that is the most visible, and make sure the box shows only that one copy: if the copies overlap, take the copy in front and keep the box tight around it. For the base: the full landscape area.
- `relativeSize`: the real longest side of one copy of the object, divided by the real longest side of the base, as in the scene. The value is more than 0 and not more than 1. The base has `relativeSize` 1. Objects that are further back look smaller in the image, so measure each object against the base at the same depth:
  1. Take the copy that is nearest to the camera: the copy with the lowest bottom edge in the image.
  2. Measure the longest side of this one copy in pixels. If copies overlap, measure one copy only, not the group. If the longest side points toward the camera or a part of the object is hidden, the object looks shorter in the image: estimate its real full length from the visible width and height and the normal proportions of the object. For example, an animal on four legs that faces the camera is longer from nose to tail than it is high.
  3. Measure the longest side of the full base in pixels, at the depth of this copy. Do not use the width of the base at the image row of the copy: if the base is turned or has an irregular shape, a row crosses only a part of it. The depth is the distance from the camera, not the height in the image: an object on a high structure is not further back.
  4. `relativeSize` = step 2 / step 3, rounded to 2 decimals.
  5. Compare the parts with each other. Their sizes must have the same order and ratios as in the scene. Check each small prop against a figure near it, for example a prop that is as long as a figure is tall has the same `relativeSize`.

## Output

Return ONLY one JSON object, with no other text:

{"parts": [{"id": "reindeer", "name": "Reindeer", "description": "standing adult reindeer with large antlers, brown body, white chest and belly", "kind": "figure", "count": 2, "bbox": [0.74, 0.48, 0.82, 0.62], "relativeSize": 0.2}]}

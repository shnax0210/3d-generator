# Pick the filament color of each part

The image shows a toy playset scene. The buyer prints each part below in one color of PLA filament. Pick the color of each part, so that the printed set looks like the scene.

## Rules

- Use only these colors: {palette}.
- Pick the main color of the object in the scene, for example `white` for snow, `brown` for wood. If no color is close, pick the nearest one.
- For the base, pick the color of the largest terrain area.

## Parts

{parts}

## Output

Return ONLY one JSON object, with no other text. It has the color of every part id:

{{"colors": {{"husky": "gray", "base": "white"}}}}

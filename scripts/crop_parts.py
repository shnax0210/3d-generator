from three_d_generator.crop_parts import crop_parts
from three_d_generator.product import run_step_script

run_step_script(crop_parts, "Crop each part from the scene image by its bbox to crop.png.")

from three_d_generator.generate_models import generate_models
from three_d_generator.product import run_step_script

run_step_script(generate_models, "Generate an untextured HD model of each part from its 4 views with Tripo and download it as raw.glb.")

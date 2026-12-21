from three_d_generator.cli import run_step_script
from three_d_generator.pipeline.steps.generate_models import generate_models

run_step_script(generate_models, "Generate an untextured HD model of each part from its reference image with Tripo and download it as raw.glb.")

from three_d_generator.cli import run_step_script
from three_d_generator.pipeline.steps.prepare_models import prepare_models

run_step_script(prepare_models, "Repair, orient, cut flat bottom, scale and decimate raw models to model.stl.")

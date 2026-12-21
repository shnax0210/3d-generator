from three_d_generator.cli import run_step_script
from three_d_generator.pipeline.steps.check_models import check_models

run_step_script(check_models, "Check model.stl meshes for printability, render views and the product overview sheet.")

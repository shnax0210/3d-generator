from three_d_generator.cli import run_step_script
from three_d_generator.pipeline.steps.generate_views import generate_views

run_step_script(generate_views, "Generate the front, left, back and right views of each part from its reference with Tripo.")

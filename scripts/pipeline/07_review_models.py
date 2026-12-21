from three_d_generator.cli import run_step_script
from three_d_generator.pipeline.steps.review_models import review_models

run_step_script(review_models, "Ask AI to compare model renders with the reference image; approve or reject each part.")

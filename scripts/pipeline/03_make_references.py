from three_d_generator.cli import run_step_script
from three_d_generator.pipeline.steps.make_references import make_references

run_step_script(make_references, "Crop each part from the scene by its bbox to crop.png, then generate a clean, isolated reference.png from the crop (REFERENCE_BACKEND=studio|split).")

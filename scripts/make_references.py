from three_d_generator.make_references import make_references
from three_d_generator.product import run_step_script

run_step_script(make_references, "Generate a clean, isolated reference.png per part from its crop (REFERENCE_BACKEND=studio|split).")

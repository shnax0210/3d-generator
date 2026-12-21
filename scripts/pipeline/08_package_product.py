from three_d_generator.cli import run_step_script
from three_d_generator.pipeline.steps.package_product import package_product

run_step_script(package_product, "Zip the STLs of all non-declined, non-rejected parts into at most 5 zips under 20 MB each, then pack them into one Bambu Studio project 3MF with plates, one filament color per part and print settings.")

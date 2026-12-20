from three_d_generator.package_product import package_product
from three_d_generator.product import run_step_script

run_step_script(package_product, "Zip the STLs of all non-declined, non-rejected parts into at most 5 zips under 20 MB each.")

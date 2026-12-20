import argparse
from pathlib import Path

from three_d_generator.paths import PRODUCTS_ROOT
from three_d_generator.pipeline.summary import summary
from three_d_generator.product.store import last_product_dir

parser = argparse.ArgumentParser(description="Print the run summary of a product: packaged, rejected and declined parts and zip files.")
parser.add_argument("-i", "--input", help=f"Path to the product folder, the last changed folder in {PRODUCTS_ROOT} by default.")
args = parser.parse_args()

print(summary(Path(args.input) if args.input else last_product_dir()))

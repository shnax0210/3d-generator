import argparse
from pathlib import Path

from three_d_generator.paths import PRODUCTS_ROOT
from three_d_generator.pipeline.steps.create_product import create_product

parser = argparse.ArgumentParser(description="Create a product folder with the scene image and an empty product.json.")
parser.add_argument("-s", "--scene", required=True, help="Path to the scene image.")
parser.add_argument("-n", "--name", required=True, help="Product name slug (lowercase letters, digits, dashes), e.g. frosty-falls.")
parser.add_argument("-o", "--output", default=str(PRODUCTS_ROOT), help="Path to the root folder where the product folder is created.")
args = parser.parse_args()

print(create_product(Path(args.scene), args.name, Path(args.output)))

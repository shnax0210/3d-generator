import argparse
from pathlib import Path

from three_d_generator.paths import PRODUCTS_ROOT
from three_d_generator.pipeline.runner import REVIEWS, STEP_NAMES, run_pipeline
from three_d_generator.pipeline.steps.create_product import create_product

parser = argparse.ArgumentParser(description="Turn one scene image into print-ready STL files of a playset.")
parser.add_argument("--name", required=True, help=f"Product name (slug), the product folder is {PRODUCTS_ROOT}/<name>.")
parser.add_argument("--scene", help="Scene image, required only on the first run of a product.")
parser.add_argument("--review", default="", help=f"Comma-separated steps to pause after for a human review: {','.join(REVIEWS)} or all.")
parser.add_argument("--from", dest="start", choices=STEP_NAMES, default=STEP_NAMES[0], help="First step to run.")
parser.add_argument("--to", dest="end", choices=STEP_NAMES, default=STEP_NAMES[-1], help="Last step to run.")
args = parser.parse_args()

reviews = set(REVIEWS) if args.review == "all" else {review for review in args.review.split(",") if review}
unknown = reviews - set(REVIEWS)
if unknown:
    parser.error(f"unknown reviews: {sorted(unknown)}")

product_dir = create_product(Path(args.scene), args.name) if args.scene else PRODUCTS_ROOT / args.name
run_pipeline(product_dir, args.start, args.end, reviews)

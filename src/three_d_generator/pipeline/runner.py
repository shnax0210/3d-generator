from collections.abc import Callable
from pathlib import Path

from three_d_generator.cli import Step
from three_d_generator.pipeline.steps.check_models import check_models
from three_d_generator.pipeline.steps.generate_models import generate_models
from three_d_generator.pipeline.steps.generate_views import generate_views
from three_d_generator.pipeline.steps.make_references import make_references
from three_d_generator.pipeline.steps.package_product import package_product
from three_d_generator.pipeline.steps.plan_parts import plan_parts
from three_d_generator.pipeline.steps.prepare_models import prepare_models
from three_d_generator.pipeline.steps.review_models import review_models
from three_d_generator.pipeline.summary import summary
from three_d_generator.product.store import PRODUCT_FILE, load_product, part_dir

STEPS: list[tuple[str, Step]] = [
    ("plan", plan_parts),
    ("references", make_references),
    ("views", generate_views),
    ("models", generate_models),
    ("prepare", prepare_models),
    ("check", check_models),
    ("review", review_models),
    ("package", package_product),
]
STEP_NAMES = [name for name, _ in STEPS]

REVIEWS: dict[str, tuple[str, Callable[[dict], list[str]]]] = {
    "plan": ("plan", lambda part: []),
    "references": ("references", lambda part: [part["reference"]["file"]] if "reference" in part else []),
    "views": ("views", lambda part: list(part.get("views", {}).get("files", {}).values())),
    "models": ("review", lambda part: part.get("renders", [])),
}


def __pause(product_dir: Path, review: str) -> None:
    files_of = REVIEWS[review][1]
    product = load_product(product_dir)
    print(f"\nReview '{review}': check these files, edit {PRODUCT_FILE} (e.g. set a part status to DECLINED), "
          "or redo a part with its step script (-p <id> -rd) in another terminal.")
    print(f"  {product_dir / PRODUCT_FILE}")
    if "overview" in product and review == "models":
        print(f"  {product_dir / product['overview']}")
    for part in product["parts"]:
        for file in files_of(part):
            print(f"  [{part['status']}] {part_dir(product_dir, part['id']) / file}")
    input("Press Enter to continue...")


def run_pipeline(product_dir: Path, start: str, end: str, reviews: set[str]) -> None:
    gates = {REVIEWS[review][0]: review for review in reviews}
    for name, step in STEPS[STEP_NAMES.index(start):STEP_NAMES.index(end) + 1]:
        print(f"\n=== {name} ===")
        step(product_dir, None, False)
        if name in gates:
            __pause(product_dir, gates[name])
    print(f"\n{summary(product_dir)}")

from collections.abc import Callable
from pathlib import Path

from three_d_generator.cli import Step
from three_d_generator.paths import SCRIPTS_DIR
from three_d_generator.pipeline.steps.check_models import check_models
from three_d_generator.pipeline.steps.generate_models import generate_models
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


def __run_in_process(name: str, product_dir: Path) -> None:
    dict(STEPS)[name](product_dir, None, False)


def step_script(name: str) -> Path:
    [script] = (SCRIPTS_DIR / "pipeline").glob(f"*_{dict(STEPS)[name].__name__}.py")
    return script


def run_pipeline(
    product_dir: Path,
    start: str,
    end: str,
    reviews: set[str],
    run_step: Callable[[str, Path], None] = __run_in_process,
    pause: Callable[[Path, str], None] = __pause,
) -> None:
    gates = {REVIEWS[review][0]: review for review in reviews}
    for name in STEP_NAMES[STEP_NAMES.index(start):STEP_NAMES.index(end) + 1]:
        print(f"\n=== {name} ===")
        run_step(name, product_dir)
        if name in gates:
            pause(product_dir, gates[name])
    print(f"\n{summary(product_dir)}")

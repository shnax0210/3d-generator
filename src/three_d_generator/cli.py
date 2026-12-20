import argparse
from collections.abc import Callable
from pathlib import Path

from three_d_generator.paths import PRODUCTS_ROOT
from three_d_generator.product.store import last_product_dir

Step = Callable[[Path, list[str] | None, bool], None]


def add_step_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-i", "--input", help=f"Path to the product folder, the last changed folder in {PRODUCTS_ROOT} by default.")
    parser.add_argument("-p", "--part", nargs="+", help="Part ids to process, all parts by default. Named REJECTED parts are processed too.")
    parser.add_argument("-rd", "--redo", action="store_true", help="Redo work that is already done.")


def step_args(args: argparse.Namespace) -> tuple[Path, list[str] | None, bool]:
    return Path(args.input) if args.input else last_product_dir(), args.part, args.redo


def run_step_script(step: Step, description: str) -> None:
    parser = argparse.ArgumentParser(description=description)
    add_step_args(parser)
    step(*step_args(parser.parse_args()))

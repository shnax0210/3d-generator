from pathlib import Path

from three_d_generator.integrations.ai import Ai, default_ai, read_prompt
from three_d_generator.product.model import PartStatus, accept, reject, selected_parts
from three_d_generator.product.store import load_product, part_dir, save_product

VERDICTS = {PartStatus.APPROVED, PartStatus.REJECTED}


def __review(ai: Ai, prompt: str, folder: Path, part: dict) -> dict:
    reference = part.get("reference", {}).get("file") or part["crop"]
    images = [folder / file for file in [reference, *part["renders"]]]
    answer = ai.ask(f"{prompt}\n\nPart: {part['name']} ({part['kind']}): {part['description']}", images)
    if answer.get("verdict") not in VERDICTS or not isinstance(answer.get("notes"), str):
        raise ValueError(f"{part['id']}: invalid review answer: {answer}")
    return {"verdict": answer["verdict"], "notes": answer["notes"]}


def review_models(product_dir: Path, part_ids: list[str] | None, redo: bool) -> None:
    product = load_product(product_dir)
    ai = default_ai()
    prompt = read_prompt("review_models")
    for part in selected_parts(product, part_ids):
        if "renders" not in part:
            print(f"{part['id']}: no renders, skipped")
            continue
        if not part["check"]["passed"]:
            print(f"{part['id']}: failed the mesh check, skipped")
            continue
        if "review" in part and not redo:
            continue

        review = __review(ai, part.get("reviewPrompt") or prompt, part_dir(product_dir, part["id"]), part)
        part["review"] = review
        if review["verdict"] == PartStatus.APPROVED:
            accept(part, PartStatus.APPROVED)
        else:
            reject(part, review["notes"])
        save_product(product_dir, product)
        print(f"{part['id']}: {review['verdict']}: {review['notes']}")

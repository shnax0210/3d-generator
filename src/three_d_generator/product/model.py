import re
from enum import StrEnum


class PartStatus(StrEnum):
    UNSET = "UNSET"
    APPROVED = "APPROVED"
    DECLINED = "DECLINED"
    REJECTED = "REJECTED"


class PartKind(StrEnum):
    BASE = "base"
    FIGURE = "figure"
    ACCESSORY = "accessory"


SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
NOT_PACKAGED = (PartStatus.DECLINED, PartStatus.REJECTED)
# ponytail: a zipped binary STL is ~23 bytes per face and Etsy allows 5 zips of 20 MB, which fits 1 base + 11 parts; more parts need lower budgets.
FACE_BUDGETS = {PartKind.BASE: 700_000, PartKind.FIGURE: 200_000, PartKind.ACCESSORY: 200_000}
ZIP_LIMIT_BYTES = 19_500_000
MAX_ZIPS = 5


def face_limit(part: dict) -> int:
    return part.get("faceLimit", FACE_BUDGETS[PartKind(part["kind"])])


def __is_selected(part: dict, part_ids: list[str] | None) -> bool:
    if part["status"] == PartStatus.DECLINED:
        return False
    if part_ids is None:
        return part["status"] != PartStatus.REJECTED
    return part["id"] in part_ids


def selected_parts(product: dict, part_ids: list[str] | None) -> list[dict]:
    unknown = set(part_ids or []) - {part["id"] for part in product["parts"]}
    if unknown:
        raise ValueError(f"Unknown part ids: {sorted(unknown)}")
    return [part for part in product["parts"] if __is_selected(part, part_ids)]


def reject(part: dict, reason: str) -> None:
    part["status"] = PartStatus.REJECTED
    part["rejectReason"] = reason


def accept(part: dict, status: PartStatus) -> None:
    part["status"] = status
    part.pop("rejectReason", None)

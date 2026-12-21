import io
import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel

from three_d_generator.paths import PRODUCTS_ROOT
from three_d_generator.pipeline.colors import PALETTE
from three_d_generator.pipeline.runner import REVIEWS, STEP_NAMES
from three_d_generator.pipeline.steps.create_product import create_product
from three_d_generator.pipeline.steps.make_references import REFERENCE_FILE
from three_d_generator.pipeline.steps.plan_parts import part_errors
from three_d_generator.pipeline.summary import summary
from three_d_generator.product.model import SLUG, PartStatus, accept
from three_d_generator.product.store import PRODUCT_FILE, load_product, part_dir, save_product
from three_d_generator.web.jobs import Job, JobConflict

STATIC_DIR = Path(__file__).parent / "static"
SCENE_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp"]
EDITABLE_FIELDS = ["status", "name", "description", "count", "bbox", "targetSizeMm", "color"]
STATUSES = [status.value for status in PartStatus]
# The plan step ignores -p and plans the whole product again.
REDO_STEPS = [step for step in STEP_NAMES if step != "plan"]
FIELD_CHECKS = {
    "status": (f"status is not in {STATUSES}", lambda value: value in STATUSES),
    "color": (f"color is not in {list(PALETTE)}", lambda value: value in list(PALETTE)),
    "targetSizeMm": ("targetSizeMm is not an integer greater than 0", lambda value: type(value) is int and value > 0),
}


class JobRequest(BaseModel):
    name: str
    start: str = STEP_NAMES[0]
    end: str = STEP_NAMES[-1]
    reviews: list[str] = []


def __product_dir(root: Path, name: str) -> Path:
    if not SLUG.fullmatch(name):
        raise HTTPException(400, f"Product name is not a slug: {name!r}")
    product_dir = root / name
    if not (product_dir / PRODUCT_FILE).exists():
        raise HTTPException(404, f"Product {name} does not exist")
    return product_dir


def __part(product: dict, part_id: str) -> dict:
    part = next((part for part in product["parts"] if part["id"] == part_id), None)
    if part is None:
        raise HTTPException(404, f"Part {part_id} does not exist in product {product['name']}")
    return part


def __check_not_running(job: Job) -> None:
    if job.is_running():
        raise HTTPException(409, "A step is running, wait for it or stop it")


def __image(body: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(body))
        image.load()
    except OSError as error:
        raise HTTPException(400, f"Body is not an image: {error}") from error
    return image


def __product_names(root: Path) -> list[str]:
    files = sorted(root.glob(f"*/{PRODUCT_FILE}"), key=lambda path: path.stat().st_mtime, reverse=True)
    return [file.parent.name for file in files]


def __change_errors(part: dict, changes: dict) -> list[str]:
    unknown = sorted(set(changes) - set(EDITABLE_FIELDS))
    if unknown:
        return [f"fields {unknown} are not editable, editable fields are {EDITABLE_FIELDS}"]
    wrong = [message for field, (message, ok) in FIELD_CHECKS.items() if field in changes and not ok(changes[field])]
    return part_errors({**part, **changes}) + wrong


def __job_errors(request: JobRequest) -> list[str]:
    checks = {
        f"start and end are not steps in {STEP_NAMES} in this order":
            request.start in STEP_NAMES and request.end in STEP_NAMES and STEP_NAMES.index(request.start) <= STEP_NAMES.index(request.end),
        f"reviews are not in {list(REVIEWS)}": all(review in list(REVIEWS) for review in request.reviews),
    }
    return [message for message, ok in checks.items() if not ok]


def create_app(products_root: Path = PRODUCTS_ROOT, job: Job | None = None) -> FastAPI:
    job = job or Job(products_root)
    products_root.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="3d-generator")

    @app.exception_handler(JobConflict)
    def job_conflict(request: Request, error: JobConflict) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/meta")
    def meta() -> dict:
        return {"steps": STEP_NAMES, "reviews": list(REVIEWS), "palette": PALETTE, "statuses": STATUSES, "redoSteps": REDO_STEPS}

    @app.get("/api/products")
    def products() -> list[str]:
        return __product_names(products_root)

    @app.post("/api/products")
    async def new_product(request: Request, name: str, ext: str) -> dict:
        if ext not in SCENE_EXTENSIONS:
            raise HTTPException(400, f"Scene extension {ext!r} is not in {SCENE_EXTENSIONS}")
        body = await request.body()
        __image(body)
        with tempfile.TemporaryDirectory() as temp:
            scene = Path(temp) / f"scene{ext}"
            scene.write_bytes(body)
            try:
                create_product(scene, name, products_root)
            except ValueError as error:
                raise HTTPException(400, str(error)) from error
        return {"name": name}

    @app.get("/api/products/{name}")
    def product(name: str) -> dict:
        product_dir = __product_dir(products_root, name)
        return {"product": load_product(product_dir), "summary": summary(product_dir)}

    @app.patch("/api/products/{name}/parts/{part_id}")
    def edit_part(name: str, part_id: str, changes: Annotated[dict, Body()]) -> dict:
        __check_not_running(job)
        product_dir = __product_dir(products_root, name)
        product = load_product(product_dir)
        part = __part(product, part_id)
        errors = __change_errors(part, changes)
        if errors:
            raise HTTPException(422, errors)

        status = changes.pop("status", None)
        part.update(changes)
        if status:
            accept(part, PartStatus(status))
        save_product(product_dir, product)
        return part

    @app.put("/api/products/{name}/parts/{part_id}/reference")
    async def upload_reference(request: Request, name: str, part_id: str) -> dict:
        __check_not_running(job)
        product_dir = __product_dir(products_root, name)
        product = load_product(product_dir)
        part = __part(product, part_id)
        image = __image(await request.body())

        image.convert("RGBA" if "A" in image.getbands() else "RGB").save(part_dir(product_dir, part_id) / REFERENCE_FILE, "PNG")
        part["reference"] = {"file": REFERENCE_FILE}
        save_product(product_dir, product)
        return part

    @app.post("/api/products/{name}/parts/{part_id}/redo")
    def redo(name: str, part_id: str, step: str) -> dict:
        __part(load_product(__product_dir(products_root, name)), part_id)
        if step not in REDO_STEPS:
            raise HTTPException(400, f"Step {step!r} is not in {REDO_STEPS}")
        return job.redo(name, step, part_id)

    @app.get("/api/job")
    def job_state() -> dict:
        return job.snapshot()

    @app.post("/api/job")
    def start_job(request: JobRequest) -> dict:
        __product_dir(products_root, request.name)
        errors = __job_errors(request)
        if errors:
            raise HTTPException(422, errors)
        return job.start(request.name, request.start, request.end, set(request.reviews))

    @app.post("/api/job/continue")
    def continue_job() -> dict:
        return job.resume()

    @app.post("/api/job/stop")
    def stop_job() -> dict:
        return job.stop()

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.mount("/files", StaticFiles(directory=products_root), name="files")
    return app

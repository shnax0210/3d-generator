import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from three_d_generator.pipeline.steps.make_references import __prompt
from three_d_generator.pipeline.steps.review_models import review_models
from three_d_generator.product.model import face_limit, selected_parts
from three_d_generator.product.store import save_product
from three_d_generator.web.app import create_app
from three_d_generator.web.jobs import Job, step_command

PART = {"id": "deer", "name": "Deer", "description": "deer", "kind": "figure", "count": 1, "bbox": [0.1, 0.1, 0.2, 0.2],
        "relativeSize": 0.2, "targetSizeMm": 47, "color": "brown", "status": "UNSET"}


def fake_step(step: str, product_dir: Path, part_id: str | None) -> list[str]:
    return [sys.executable, "-c", f"print('fake {step} {part_id}')"]


def wait_for(client: TestClient, state: str) -> dict:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        job = client.get("/api/job").json()
        if job["state"] == state:
            return job
        assert job["state"] not in ("failed", "stopped"), job
        time.sleep(0.05)
    raise AssertionError(f"job did not reach {state}: {job}")


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    save_product(root / "noise", {"name": "noise", "scene": "scene.jpg", "parts": [PART]})
    client = TestClient(create_app(root, Job(root, fake_step)))

    assert client.post("/api/job", json={"name": "noise", "start": "plan", "end": "check", "reviews": ["plan"]}).status_code == 200
    job = wait_for(client, "waiting")
    assert job["review"] == "plan" and "fake plan None" in job["log"], job
    assert client.post("/api/job", json={"name": "noise", "start": "plan", "end": "check", "reviews": []}).status_code == 409

    path = "/api/products/noise/parts/deer"
    meta = client.get("/api/meta").json()
    assert client.post(f"{path}/redo?step=review&cascade=true").status_code == 200
    job = wait_for(client, "waiting")
    assert job["review"] == "plan" and not job["error"]
    assert [line for line in job["log"] if line.startswith("fake ")] == ["fake plan None", "fake review deer", "fake package deer"]

    assert client.post("/api/job/continue").status_code == 200
    job = wait_for(client, "done")
    assert "fake check None" in job["log"] and "fake review None" not in job["log"], job

    for step, cascade, expected in [("prepare", False, ["prepare"]), ("plan", True, meta["steps"]), ("package", True, ["package"])]:
        assert client.post(f"{path}/redo", params={"step": step, "cascade": cascade}).status_code == 200
        job = wait_for(client, "done")
        assert [line for line in job["log"] if line.startswith("fake ")] == [f"fake {name} deer" for name in expected], job

    failure = TestClient(create_app(root, Job(root, lambda *_: [sys.executable, "-c", "raise SystemExit(1)"])))
    assert failure.post(f"{path}/redo?step=references&cascade=true").status_code == 200
    job = wait_for(failure, "failed")
    assert job["step"] == "references" and len([line for line in job["log"] if line.startswith("$ ")]) == 1, job

    response = client.patch("/api/products/noise/parts/deer", json={"bbox": [0.5, 0.5, 0.1, 0.1]})
    assert response.status_code == 422 and any("bbox" in error for error in response.json()["detail"]), response.text
    Image.new("RGB", (100, 100)).save(root / "noise/scene.jpg")
    for bounds, size in [([0, 0, 0.5, 0.5], (54, 54)), ([0.999, 0.999, 1, 1], (1, 1))]:
        part = client.patch(path, json={"bbox": bounds}).json()
        assert part["bbox"] == bounds and part["crop"] == "crop.png"
        with Image.open(root / "noise/parts/deer/crop.png") as crop:
            assert crop.size == size

    response = client.patch("/api/products/noise/parts/deer", json={"status": "APPROVED", "color": "red"})
    assert response.status_code == 200 and response.json()["color"] == "red", response.text

    assert face_limit(PART) == meta["faceBudgets"]["figure"]
    for change in [{"faceLimit": 499}, {"faceLimit": 2000001}, {"minWallMm": 0}, {"referencePrompt": 1}, {"reviewPrompt": []}]:
        assert client.patch(path, json=change).status_code == 422
    for change in [{"modelSource": "text"}, {"modelPrompt": "Deer"}, {"negativePrompt": "Base"},
                   {"modelVersion": []}, {"geometryQuality": "ultra"}]:
        assert client.patch(path, json=change).status_code == 422
    detailed = {"geometryQuality": "detailed", "faceLimit": 5000000}
    assert detailed.items() <= client.patch(path, json=detailed).json().items()
    assert client.patch(path, json={"geometryQuality": "standard"}).status_code == 422
    assert client.patch(path, json={"modelVersion": "v3.1-20260211"}).status_code == 422

    settings = {"referencePrompt": "One {name}, {targetSizeMm} mm", "reviewPrompt": "Check the antlers", "faceLimit": 100000, "minWallMm": 2}
    part = client.patch(path, json=settings).json()
    assert settings.items() <= part.items() and face_limit(part) == 100000
    assert __prompt({"parts": [part]}, part) == "One Deer, 47 mm"
    part.pop("relativeSize")
    part.update(crop="crop.png", renders=["front.png"], check={"passed": True})
    save_product(root / "noise", {"name": "noise", "scene": "scene.jpg", "parts": [part]})
    with patch("three_d_generator.pipeline.steps.review_models.default_ai") as ai:
        ai.return_value.ask.return_value = {"verdict": "APPROVED", "notes": "OK"}
        review_models(root / "noise", ["deer"], True)
        assert ai.return_value.ask.call_args.args[0].startswith(settings["reviewPrompt"])

    part = client.patch(path, json={"referencePrompt": "", "reviewPrompt": "", "status": "REJECTED"}).json()
    assert "referencePrompt" not in part and "reviewPrompt" not in part and part["rejectReason"]
    assert client.get("/api/products/noise").status_code == 200
    assert "-rd" not in step_command("package", root / "noise", "deer")
    assert "-rd" in step_command("models", root / "noise", "deer")

    parts = "/api/products/noise/parts"
    selection = {"name": "Red Sled", "kind": "accessory", "color": "red", "bbox": [0, 0, 0.2, 0.1]}
    for change in [{"name": "  "}, {"id": "../deer"}, {"kind": "toy"}, {"color": "pink"},
                   {"bbox": [False, 0, 1, 1]}, {"bbox": [0, 0, 0, 1]}, {"bbox": [0, 0, 1, 2]}]:
        assert client.post(parts, json=selection | change).status_code == 422
    with patch.object(Job, "is_running", return_value=True):
        assert client.post(parts, json=selection).status_code == 409
        assert client.patch(path, json={"status": "DECLINED"}).status_code == 409

    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (100, 200)).save(root / "noise/scene.jpg", exif=exif)
    added = client.post(parts, json=selection)
    sled = added.json()
    assert added.status_code == 201 and selection.items() <= sled.items(), sled
    assert sled["id"] == "red-sled" and sled["targetSizeMm"] == 47 and sled["status"] == "UNSET"
    with Image.open(root / "noise/parts/red-sled" / sled["crop"]) as crop:
        assert crop.size == (43, 11)
    removed = client.patch(path, json={"status": "DECLINED"}).json()
    product = client.get("/api/products/noise").json()["product"]
    assert selected_parts(product, None) == [sled]
    assert client.patch(path, json={"status": removed["statusBeforeDecline"]}).json() == part
    (root / "noise/parts/red-sled-2").mkdir()
    assert client.post(parts, json=selection).json()["id"] == "red-sled-3"
    base = selection | {"name": "Base", "kind": "base"}
    assert client.post(parts, json=base).json()["targetSizeMm"] == 235
    assert client.post(parts, json=base).status_code == 422

print("test_web: OK")

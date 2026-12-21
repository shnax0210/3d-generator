import sys
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from three_d_generator.product.store import save_product
from three_d_generator.web.app import create_app
from three_d_generator.web.jobs import Job

PART = {"id": "deer", "name": "Deer", "description": "deer", "kind": "figure", "count": 1, "bbox": [0.1, 0.1, 0.2, 0.2],
        "relativeSize": 0.2, "targetSizeMm": 47, "color": "brown", "status": "UNSET"}


def fake_step(step: str, product_dir: Path, part_id: str | None) -> list[str]:
    return [sys.executable, "-c", f"print('fake {step}')"]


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
    assert job["review"] == "plan" and "fake plan" in job["log"], job
    assert client.post("/api/job", json={"name": "noise", "start": "plan", "end": "check", "reviews": []}).status_code == 409

    assert client.post("/api/job/continue").status_code == 200
    job = wait_for(client, "done")
    assert "fake check" in job["log"] and "fake review" not in job["log"], job

    response = client.patch("/api/products/noise/parts/deer", json={"bbox": [0.5, 0.5, 0.1, 0.1]})
    assert response.status_code == 422 and any("bbox" in error for error in response.json()["detail"]), response.text
    response = client.patch("/api/products/noise/parts/deer", json={"status": "APPROVED", "color": "red"})
    assert response.status_code == 200 and response.json()["color"] == "red", response.text

print("test_web: OK")

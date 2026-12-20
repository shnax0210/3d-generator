import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

import httpx
from playwright.sync_api import Page, sync_playwright

from three_d_generator.integrations.http import download

CDP_URL = "http://localhost:9222"
STUDIO_ORIGIN = "https://studio.tripo3d.ai"
STUDIO_URL = f"{STUDIO_ORIGIN}/workspace/generate-image"
API_URL = "https://api.tripo3d.ai/v2/studio"
MODEL_VERSION = "gemini_3.1_flash_image_preview"


class ImageEditor(ABC):
    @abstractmethod
    def submit(self, prompt: str, image: Path, scale: str) -> str: ...

    @abstractmethod
    def wait(self, task_id: str, target: Path, label: str) -> None: ...


class __TripoStudioImages(ImageEditor):
    __POLL_SECONDS = 5
    __MAX_WAIT_SECONDS = 600
    __FAILED = frozenset({"failed", "fail", "cancelled", "banned", "expired"})

    def __init__(self, page: Page, token: str) -> None:
        self.__page = page
        self.__token = token

    def __post(self, path: str, body: dict) -> dict:
        headers = {"Authorization": f"Bearer {self.__token}", "Origin": STUDIO_ORIGIN, "Referer": f"{STUDIO_ORIGIN}/"}
        response = httpx.post(f"{API_URL}/{path}", json=body, headers=headers, timeout=60)
        payload = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        if response.is_error or payload.get("code") != 0:
            raise RuntimeError(f"Tripo Studio {path} failed: HTTP {response.status_code}: {response.text}")
        return payload["data"]

    # The page's own uploader signs the S3 PUT with temporary STS credentials, so the file goes through its file input.
    def __upload(self, image: Path) -> dict:
        self.__page.goto(STUDIO_URL)
        is_upload = lambda response: response.request.method == "PUT" and "amazonaws.com" in response.url
        with self.__page.expect_response(is_upload, timeout=60_000) as info:
            self.__page.locator('input[type=file][accept^="image"]').set_input_files(image)
        if not info.value.ok:
            raise RuntimeError(f"Upload of {image} failed: HTTP {info.value.status}")
        url = urlparse(info.value.url)
        return {"bucket": url.hostname.split(".")[0], "key": url.path.lstrip("/")}

    def submit(self, prompt: str, image: Path, scale: str) -> str:
        uploaded = self.__upload(image)
        audit = self.__post("audit/image", {"image": uploaded})["result"]
        if audit != "pass":
            raise RuntimeError(f"Tripo Studio rejected {image} in its content audit: {audit}")
        body = {
            "if_upload": True, "sketch_to_render": False, "t_pose": False, "amount": 1, "model_version": MODEL_VERSION,
            "prompt": prompt, "resolution": "1K", "scale": scale,
            "image": {**uploaded, "image_audit_result": audit, "image_source": "upload"},
        }
        return self.__post("image/gen_image_v2", body)["task_id"]

    def wait(self, task_id: str, target: Path, label: str) -> None:
        deadline = time.monotonic() + self.__MAX_WAIT_SECONDS
        while time.monotonic() < deadline:
            asset = self.__post("image/get_image_asset", {"asset_id": task_id})
            if asset["status"] == "success":
                download(asset["output"]["data"][0]["url"], target)
                return
            if asset["status"] in self.__FAILED:
                raise RuntimeError(f"{label}: image task {task_id} did not succeed: {asset}")
            time.sleep(self.__POLL_SECONDS)
        raise TimeoutError(f"{label}: image task {task_id} is not done after {self.__MAX_WAIT_SECONDS} s, re-run to resume it")


# ponytail: drives the user's logged-in Chrome (started with --remote-debugging-port=9222) and Tripo Studio's private web API; breaks if Tripo changes it. Upgrade: an official image-edit API key.
@contextmanager
def connect() -> Iterator[ImageEditor]:
    with sync_playwright() as playwright:
        browser = playwright.chromium.connect_over_cdp(CDP_URL)
        page = browser.contexts[0].new_page()
        try:
            has_token = lambda request: request.url.startswith(API_URL) and "authorization" in request.headers
            with page.expect_request(has_token, timeout=60_000) as info:
                page.goto(STUDIO_URL)
            yield __TripoStudioImages(page, info.value.headers["authorization"].removeprefix("Bearer "))
        finally:
            page.close()

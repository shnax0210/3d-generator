import json
import mimetypes
import time
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path

import httpx
from mcp_compressor import BackendConfig, CompressedSession, CompressedSessionConfig, start_compressed_session
from PIL import Image

SERVER = "tripo"
SERVERS = {SERVER: {"url": "https://msapi.tripo3d.ai/mcp", "oauth_app_name": "3d-generator"}}
IMAGE_TOOLS = {"tripo_split_image", "tripo_upscale_image", "tripo_generate_multiview_images"}
__HTTP_TIMEOUT_SECONDS = 300


class Tripo(ABC):
    @abstractmethod
    def upload_image(self, file: Path) -> str: ...

    @abstractmethod
    def find_task(self, tool: str, idempotency_key: str) -> str | None: ...

    @abstractmethod
    def submit(self, tool: str, arguments: dict) -> str: ...

    @abstractmethod
    def wait(self, tool: str, task_id: str, label: str) -> dict: ...

    @abstractmethod
    def image_asset(self, image_id: str) -> dict: ...

    @abstractmethod
    def model_export(self, export_id: str) -> dict: ...


class __CompressorTripo(Tripo):
    __POLL_SECONDS = 5
    # ponytail: a stuck task fails the run after 30 min; re-running resumes the same task.
    __MAX_WAIT_SECONDS = 1800
    # Non-terminal states are not documented (seen: submit, finalizing), terminal ones are.
    __FAILED = frozenset({"fail", "failed", "expire", "expired", "cancel", "cancelled", "banned"})

    def __init__(self, session: CompressedSession) -> None:
        self.__session = session

    def __call(self, tool: str, arguments: dict, field: str) -> dict:
        raw = self.__session.invoke(f"{SERVER}_invoke_tool", {"tool_name": tool, "tool_input": arguments})
        data = json.loads(raw)
        if not isinstance(data, dict) or field not in data:
            raise ValueError(f"{tool}: no '{field}' in response: {raw}")
        return data

    def upload_image(self, file: Path) -> str:
        content = file.read_bytes()
        arguments = {"content_type": mimetypes.guess_type(file)[0], "size_bytes": len(content)}
        grant = self.__call("tripo_create_image_upload_grant", arguments, "upload_grant")["upload_grant"]
        response = httpx.put(grant["upload_url"], content=content, headers=grant["required_headers"], timeout=60)
        if response.is_error:
            raise RuntimeError(f"Upload of {file} failed: HTTP {response.status_code}: {response.text}")
        return grant["object_key"]

    def find_task(self, tool: str, idempotency_key: str) -> str | None:
        lookup = "tripo_get_image_task_by_idempotency_key" if tool in IMAGE_TOOLS else "tripo_get_model_task_by_idempotency_key"
        data = self.__call(lookup, {"creation_tool": tool, "idempotency_key": idempotency_key}, "found")
        return data["task"]["task_id"] if data["found"] else None

    def submit(self, tool: str, arguments: dict) -> str:
        return self.__call(tool, arguments, "task")["task"]["task_id"]

    def wait(self, tool: str, task_id: str, label: str) -> dict:
        getter = "tripo_get_image_task" if tool in IMAGE_TOOLS else "tripo_get_model_task"
        deadline = time.monotonic() + self.__MAX_WAIT_SECONDS
        last = None
        while time.monotonic() < deadline:
            task = self.__call(getter, {"task_id": task_id}, "task")["task"]
            state = (task["status"], task.get("progress"))
            if state != last:
                print(f"{label}: task {task_id} {state[0]} {state[1] or ''}")
                last = state
            if task["status"] == "success":
                return task
            if task["status"] in self.__FAILED:
                raise RuntimeError(f"{label}: task {task_id} did not succeed: {task}")
            time.sleep(self.__POLL_SECONDS)
        raise TimeoutError(f"{label}: task {task_id} is not done after {self.__MAX_WAIT_SECONDS} s, re-run to resume it")

    def image_asset(self, image_id: str) -> dict:
        return self.__call("tripo_get_image_asset", {"image_id": image_id}, "image")["image"]

    def model_export(self, export_id: str) -> dict:
        return self.__call("tripo_get_model_export", {"export_id": export_id}, "export")["export"]


@contextmanager
def connect() -> Iterator[Tripo]:
    server = SERVERS[SERVER]
    backend = BackendConfig(name=SERVER, command_or_url=server["url"], oauth_app_name=server["oauth_app_name"])
    session = start_compressed_session(CompressedSessionConfig(bridge=False), [backend])
    try:
        yield __CompressorTripo(session)
    finally:
        session.close()


def run_task(tripo: Tripo, tool: str, record: dict, arguments: Callable[[], dict], save: Callable[[], None], label: str) -> dict:
    if "idempotencyKey" not in record:
        record["idempotencyKey"] = str(uuid.uuid4())
        save()
    if "taskId" not in record:
        key = record["idempotencyKey"]
        record["taskId"] = tripo.find_task(tool, key) or tripo.submit(tool, {**arguments(), "idempotency_key": key})
        save()
        print(f"{label}: {tool} task {record['taskId']}")
    return tripo.wait(tool, record["taskId"], label)


def download(url: str, file: Path) -> None:
    response = httpx.get(url, timeout=__HTTP_TIMEOUT_SECONDS, follow_redirects=True).raise_for_status()
    file.parent.mkdir(parents=True, exist_ok=True)
    if file.suffix != ".png":
        file.write_bytes(response.content)
        return
    # Tripo delivers JPEG images; the contract names them .png.
    Image.open(BytesIO(response.content)).save(file)

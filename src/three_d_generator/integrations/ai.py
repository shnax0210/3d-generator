import json
import os
import shlex
import shutil
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from tempfile import TemporaryDirectory

from three_d_generator.paths import PROMPTS_DIR

TIMEOUT_S = 900
CODEX_HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
IMAGE_INSTRUCTION = "Generate exactly one image with the image_gen tool. Use the attached images as references. Do not run shell commands. Answer only with: done"


class Ai(ABC):
    @abstractmethod
    def ask(self, prompt: str, images: list[Path]) -> dict: ...

    @abstractmethod
    def generate_image(self, prompt: str, images: list[Path], target: Path) -> None: ...


class CodexAi(Ai):
    def ask(self, prompt: str, images: list[Path]) -> dict:
        with TemporaryDirectory() as folder:
            answer_file = Path(folder) / "answer.md"
            self.__run(prompt, images, Path(folder), ["-o", str(answer_file)])
            return self.__answer(answer_file.read_text(encoding="utf-8"))

    # The read-only sandbox keeps codex from writing a substitute file, so the image can only come from image_gen.
    def generate_image(self, prompt: str, images: list[Path], target: Path) -> None:
        with TemporaryDirectory() as folder:
            completed = self.__run(f"{prompt}\n\n{IMAGE_INSTRUCTION}", images, Path(folder), ["--json"])
        events = [json.loads(line) for line in completed.stdout.splitlines()]
        thread_id = next(event["thread_id"] for event in events if event["type"] == "thread.started")
        generated = sorted((CODEX_HOME / "generated_images" / thread_id).glob("*.png"), key=lambda file: file.stat().st_mtime)
        if not generated:
            raise RuntimeError(f"Codex generated no image for {target}:\nstdout:\n{completed.stdout}\nstderr:\n{completed.stderr}")
        shutil.move(generated[-1], target)

    def __run(self, prompt: str, images: list[Path], folder: Path, options: list[str]) -> subprocess.CompletedProcess:
        image_args = [arg for image in images for arg in ("-i", str(image.resolve()))]
        args = ["codex", "exec", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only", "-C", str(folder), *options, *image_args, "--", "-"]
        completed = subprocess.run(args, input=prompt, capture_output=True, text=True, timeout=TIMEOUT_S)
        if completed.returncode != 0:
            raise RuntimeError(f"AI command failed: {shlex.join(args)}\nexit code {completed.returncode}\nstdout:\n{completed.stdout}\nstderr:\n{completed.stderr}")
        return completed

    def __answer(self, result: str) -> dict:
        # Slicing from the first "{" to the last "}" also strips ```json fences and any prose around the object.
        try:
            answer = json.loads(result[result.find("{"):result.rfind("}") + 1])
        except json.JSONDecodeError as error:
            raise ValueError(f"AI result has no valid JSON object:\n{result}") from error
        if not isinstance(answer, dict):
            raise ValueError(f"AI result is not a JSON object:\n{result}")
        return answer


def default_ai() -> Ai:
    return CodexAi()


def read_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")

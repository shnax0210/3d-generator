import json
import os
import shlex
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path

from three_d_generator.paths import PROMPTS_DIR

AI_COMMAND_ENV = "AI_COMMAND"
DEFAULT_AI_COMMAND = "claude"
TIMEOUT_S = 900


class Ai(ABC):
    @abstractmethod
    def ask(self, prompt: str, images: list[Path]) -> dict: ...


class ClaudeCodeAi(Ai):
    def __init__(self, command: list[str]) -> None:
        self.__command = command

    def ask(self, prompt: str, images: list[Path]) -> dict:
        paths = [image.resolve() for image in images]
        completed = subprocess.run(self.__args(prompt, paths), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT_S)
        raw = f"exit code {completed.returncode}\nstdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        if completed.returncode != 0:
            raise RuntimeError(f"AI command failed: {shlex.join(self.__command)}\n{raw}")
        return self.__answer(completed.stdout, raw)

    def __args(self, prompt: str, paths: list[Path]) -> list[str]:
        image_lines = "".join(f"\n- {path}" for path in paths)
        full_prompt = f"{prompt}\n\nRead these image files with the Read tool before you answer:{image_lines}" if paths else prompt
        dirs = sorted({str(path.parent) for path in paths})
        options = ["--output-format", "json", "--tools", "Read", "--allowedTools", "Read", "--no-session-persistence"]
        return [*self.__command, "-p", full_prompt, *options, *(arg for folder in dirs for arg in ("--add-dir", folder))]

    def __answer(self, stdout: str, raw: str) -> dict:
        try:
            outer = json.loads(stdout)
        except json.JSONDecodeError as error:
            raise ValueError(f"AI output is not JSON:\n{raw}") from error
        if outer.get("is_error") or not isinstance(outer.get("result"), str):
            raise RuntimeError(f"AI returned an error:\n{raw}")
        result = outer["result"]
        # Slicing from the first "{" to the last "}" also strips ```json fences and any prose around the object.
        try:
            answer = json.loads(result[result.find("{"):result.rfind("}") + 1])
        except json.JSONDecodeError as error:
            raise ValueError(f"AI result has no valid JSON object:\n{result}") from error
        if not isinstance(answer, dict):
            raise ValueError(f"AI result is not a JSON object:\n{result}")
        return answer


def default_ai() -> Ai:
    return ClaudeCodeAi(shlex.split(os.environ.get(AI_COMMAND_ENV, DEFAULT_AI_COMMAND)))


def read_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")

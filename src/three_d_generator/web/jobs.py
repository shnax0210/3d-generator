import subprocess
import sys
import threading
import traceback
from collections import deque
from collections.abc import Callable
from functools import partial
from pathlib import Path

from three_d_generator.paths import PRODUCTS_ROOT, PROJECT_ROOT
from three_d_generator.pipeline.runner import STEP_NAMES, run_pipeline, step_script

Command = Callable[[str, Path, str | None], list[str]]
LOG_LINES = 2000
SHOWN_LOG_LINES = 500
BUSY = ("running", "waiting")


class JobConflict(Exception):
    pass


class JobStopped(Exception):
    pass


def step_command(step: str, product_dir: Path, part_id: str | None) -> list[str]:
    redo = ["-p", part_id, "-rd"] if part_id and step != "package" else []
    return [sys.executable, "-u", str(step_script(step)), "-i", str(product_dir), *redo]


# ponytail: one global job runs one subprocess at a time and blocks all edits meanwhile; parallel products need one Job per product.
class Job:
    def __init__(self, products_root: Path = PRODUCTS_ROOT, command: Command = step_command) -> None:
        self.__root = products_root
        self.__command = command
        self.__lock = threading.Lock()
        self.__gate = threading.Event()
        self.__log: deque[str] = deque(maxlen=LOG_LINES)
        self.__process: subprocess.Popen | None = None
        self.__workers: list[threading.Thread] = []
        self.__stopping = False
        self.__product: str | None = None
        self.__state = "idle"
        self.__step: str | None = None
        self.__review: str | None = None
        self.__error: str | None = None

    def snapshot(self) -> dict:
        with self.__lock:
            return self.__snapshot()

    def is_running(self) -> bool:
        return self.__state == "running"

    def start(self, product: str, start: str, end: str, reviews: set[str]) -> dict:
        with self.__lock:
            if self.__state in BUSY:
                raise JobConflict(f"Job is {self.__state} for product {self.__product}")
            self.__reset(product)
        self.__spawn(partial(run_pipeline, self.__root / product, start, end, reviews, self.__execute, self.__pause), "done", "failed")
        return self.snapshot()

    def redo(self, product: str, step: str, part_id: str, cascade: bool = False) -> dict:
        with self.__lock:
            if self.__state == "running":
                raise JobConflict(f"Job is running {self.__step} for product {self.__product}")
            at_gate = self.__state == "waiting"
            if at_gate and product != self.__product:
                raise JobConflict(f"Job is waiting at a review of product {self.__product}")
            if at_gate:
                self.__state, self.__error = "running", None
            else:
                self.__reset(product)
        outcomes = ("waiting", "waiting") if at_gate else ("done", "failed")
        end = STEP_NAMES[-1] if cascade else step
        run_step = partial(self.__execute, part_id=part_id)
        self.__spawn(partial(run_pipeline, self.__root / product, step, end, set(), run_step), *outcomes)
        return self.snapshot()

    def resume(self) -> dict:
        with self.__lock:
            if self.__state != "waiting":
                raise JobConflict(f"Job is {self.__state}, not waiting at a review")
            self.__state, self.__review, self.__error = "running", None, None
            self.__gate.set()
            return self.__snapshot()

    def stop(self) -> dict:
        with self.__lock:
            if self.__state not in BUSY:
                return self.__snapshot()
            self.__stopping = True
            self.__gate.set()
            process, workers = self.__process, self.__workers
        if process:
            process.kill()
        for worker in workers:
            worker.join()
        return self.snapshot()

    def __snapshot(self) -> dict:
        return {
            "product": self.__product,
            "state": self.__state,
            "step": self.__step,
            "review": self.__review,
            "log": list(self.__log)[-SHOWN_LOG_LINES:],
            "error": self.__error,
        }

    def __reset(self, product: str) -> None:
        self.__log.clear()
        self.__stopping = False
        self.__gate.clear()
        self.__product, self.__state, self.__step, self.__review, self.__error = product, "running", None, None, None

    def __append(self, line: str) -> None:
        with self.__lock:
            self.__log.append(line)

    def __finish(self, state: str, error: str | None = None) -> None:
        with self.__lock:
            if self.__stopping:
                self.__state, self.__review, self.__error = "stopped", None, None
                return
            self.__state, self.__error = state, error

    def __spawn(self, work: Callable[[], None], finished: str, failed: str) -> None:
        worker = threading.Thread(target=self.__guarded, args=(work, finished, failed), daemon=True)
        with self.__lock:
            self.__workers = [alive for alive in self.__workers if alive.is_alive()] + [worker]
        worker.start()

    def __guarded(self, work: Callable[[], None], finished: str, failed: str) -> None:
        try:
            work()
        except Exception as error:
            self.__append(traceback.format_exc())
            self.__finish(failed, f"{type(error).__name__}: {error}")
            return
        self.__finish(finished)

    def __execute(self, step: str, product_dir: Path, part_id: str | None = None) -> None:
        command = self.__command(step, product_dir, part_id)
        with self.__lock:
            if self.__stopping:
                raise JobStopped(f"Job is stopped before step {step}")
            self.__step = step
            self.__log.append(f"$ {' '.join(command)}")
            process = subprocess.Popen(command, cwd=PROJECT_ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, encoding="utf-8", errors="replace")
            self.__process = process
        for line in process.stdout:
            self.__append(line.rstrip("\n"))
        code = process.wait()
        with self.__lock:
            self.__process = None
        if code != 0:
            raise RuntimeError(f"Step {step} exited with code {code}")

    def __pause(self, product_dir: Path, review: str) -> None:
        with self.__lock:
            if self.__stopping:
                raise JobStopped(f"Job is stopped before review {review}")
            self.__state, self.__review = "waiting", review
            self.__gate.clear()
        self.__gate.wait()
        if self.__stopping:
            raise JobStopped(f"Job is stopped at review {review}")

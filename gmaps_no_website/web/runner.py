"""One search at a time, in its own process so it can be stopped cleanly."""
from __future__ import annotations

import json
import signal
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any


class Runner:
    def __init__(self, config_path: Path) -> None:
        self._command = [
            sys.executable, "-m", "gmaps_no_website", "run", "--json",
            "--config", str(config_path.resolve()),
        ]
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        self._progress: dict[str, Any] = {}
        self._stopped = False

    def _running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def status(self) -> dict[str, Any]:
        with self._lock:
            process = self._process
            return {
                "running": self._running(),
                "stopped": self._stopped,
                "exit_code": process.poll() if process else None,
                "progress": self._progress,
            }

    def start(self) -> bool:
        with self._lock:
            if self._running():
                return False
            self._progress, self._stopped = {}, False
            process = subprocess.Popen(  # noqa: S603
                self._command, stdout=subprocess.PIPE, text=True, encoding="utf-8")
            self._process = process
        threading.Thread(target=self._follow, args=(process,), daemon=True).start()
        return True

    def _follow(self, process: subprocess.Popen[str]) -> None:
        if process.stdout is None:
            return
        for line in process.stdout:
            try:
                progress = json.loads(line)
            except ValueError:
                continue
            with self._lock:
                if process is self._process and isinstance(progress, dict):
                    self._progress = progress
        process.wait()

    def stop(self) -> None:
        with self._lock:
            process = self._process if self._running() else None
            if process is None:
                return
            self._stopped = True
        # An interrupt lets it close the browser; what was saved is kept.
        if sys.platform == "win32":
            process.terminate()
        else:
            process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

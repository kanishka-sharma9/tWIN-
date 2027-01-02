"""The Factory audit runs pytest before it can mark a task done."""

import os
import subprocess
import sys
from pathlib import Path


def test_factory_delivery() -> None:
    root = Path(__file__).resolve().parents[3]
    command = [sys.executable, "scripts/delivery.py", "check"]
    if task := os.environ.get("FACTORY_TASK_DIR"):
        command.extend(["--factory", task])
    subprocess.run(command, cwd=root, check=True)

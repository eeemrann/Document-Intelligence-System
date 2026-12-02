#!/usr/bin/env python3
"""One-command local verification for the production package."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str], cwd: Path = ROOT) -> None:
    print("$", " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, check=True, env=os.environ.copy())


def main() -> None:
    run([sys.executable, "-m", "compileall", "-q", "backend"])
    run([sys.executable, "-m", "pytest"])
    run(["ruff", "check", "backend", "tests"])
    run(["mypy", "backend/app"])
    run([sys.executable, "scripts/demo_production.py"])
    run([sys.executable, "scripts/evaluate_production.py"])
    run(["npm", "run", "typecheck"], ROOT / "frontend")
    run(["npm", "run", "build"], ROOT / "frontend")
    print("local verification passed")


if __name__ == "__main__":
    main()

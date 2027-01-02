"""Breaks the retriever in a throwaway copy of the repo, so you can watch the gate catch it."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COPIED = ("corpus", "eval", "rag_gate", "harness.yaml", "requirements.lock")
BEFORE, AFTER = "chunk_size=1200", "chunk_size=200"


def run_gate(repo: Path) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "PYTHONPATH": str(repo),  # the copy, not the installed checkout
        "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""),
    }
    command = [sys.executable, "-m", "tonal_harness.cli", "run", "--local", "--deterministic"]
    return subprocess.run(command, cwd=repo, env=env, capture_output=True, text=True, encoding="utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        repo = Path(folder)
        for name in COPIED:
            source = ROOT / name
            if source.is_dir():
                shutil.copytree(source, repo / name, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy(source, repo / name)

        intact = run_gate(repo)
        if intact.returncode != 0:
            print(intact.stdout + intact.stderr)
            print("The gate does not pass even before the change, so the demo would prove nothing.")
            return 1
        print("Before the change, the gate passes.")

        pipeline = repo / "rag_gate" / "pipeline.py"
        code = pipeline.read_text(encoding="utf-8")
        if code.count(BEFORE) != 1:
            print(f"Cannot find {BEFORE} in rag_gate/pipeline.py, so there is nothing to break.")
            return 1
        pipeline.write_text(code.replace(BEFORE, AFTER), encoding="utf-8", newline="\n")
        print(f"Now someone makes the chunks smaller: {BEFORE} becomes {AFTER}.\n", flush=True)

        broken = run_gate(repo)
        print(broken.stdout + broken.stderr)
        caught = broken.returncode == 1
        print(f"The gate returned exit code {broken.returncode}: {'caught' if caught else 'NOT caught'}.")
        print("This ran in a temporary copy. Your files were not touched.")
        return 0 if caught else 1


if __name__ == "__main__":
    sys.exit(main())

"""Command line: ``rag-gate evaluate`` and ``rag-gate accept-baseline``.

Exit codes: 0 pass, 1 regression, 2 the setup is wrong and nothing can be verified.
"""

import argparse
import importlib.metadata
import json
import os
import re
import sys
import traceback
from pathlib import Path

from rag_gate.errors import SetupError

# The modules that need the three libraries are imported inside the functions below, so
# that a broken install is reported as exit code 2 instead of looking like a regression.

BASELINE = Path("eval/baseline.json")
DATASET = Path("eval/dataset.json")
GATES = Path("eval/gates.json")
LOCKFILE = Path("requirements.lock")
# tonal leaves .tonal/ out of the RunHash, so writing results there does not change it.
REPORT = Path(".tonal/rag-report.json")
METRICS = Path(".tonal/rag-metrics.json")


def _check_installed_versions() -> None:
    """Scores are only comparable when they come from the locked versions."""
    try:
        lock = LOCKFILE.read_text(encoding="utf-8")
    except OSError as exc:
        raise SetupError(f"cannot read {LOCKFILE}: {exc}") from exc
    for name, locked in re.findall(r"^([\w.-]+)==([^\s;]+)", lock, re.MULTILINE):
        try:
            installed = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            raise SetupError(f"{name} {locked} is in {LOCKFILE} but not installed") from None
        if installed != locked:
            raise SetupError(f"{name} {installed} is installed but {LOCKFILE} pins {locked}")


def _run():
    from rag_gate.corpus import load_corpus
    from rag_gate.evaluation import evaluate, load_dataset
    from rag_gate.pipeline import Pipeline

    _check_installed_versions()
    return evaluate(load_dataset(DATASET), Pipeline(load_corpus(Path("corpus"))).ask)


def _evaluate() -> int:
    # First of all, before anything can fail: old results must never pass for new ones.
    METRICS.unlink(missing_ok=True)

    from rag_gate.evaluation import compare, load_baseline, load_gates

    report = _run()
    verdict = compare(report, load_baseline(BASELINE), load_gates(GATES))

    print(verdict.gates.summary_text())
    if verdict.degraded:
        print("Degraded cases:")
        for case_id, metric, before, after in verdict.degraded:
            print(f"  {case_id}: {metric} {before:.4f} -> {after:.4f}")

    METRICS.parent.mkdir(exist_ok=True)
    report.to_json(REPORT)
    failed = sum(not gate.passed for gate in verdict.gates.gates)
    METRICS.write_text(json.dumps({"gates": {"failed": failed}}), encoding="utf-8")
    return 1 if failed else 0


def _accept_baseline(reason: str) -> int:
    if os.environ.get("CI"):
        raise SetupError("the baseline only moves in a reviewed pull request, never in CI")
    if not reason.strip():
        raise SetupError("--reason cannot be blank")
    report = _run()
    report.metadata["reason"] = reason
    BASELINE.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Baseline written to {BASELINE.as_posix()}. Commit it and explain the change in the PR.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="rag-gate", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    evaluate_parser = commands.add_parser("evaluate", help="score the pipeline and apply the gates")
    evaluate_parser.add_argument(
        "--under-harness",
        action="store_true",
        help="always exit 0 and let the contract's quality-gate stage decide",
    )
    accept_parser = commands.add_parser("accept-baseline", help="make the current scores the baseline")
    accept_parser.add_argument("--reason", required=True, help="why the new scores are acceptable")
    args = parser.parse_args()

    try:
        if args.command == "accept-baseline":
            return _accept_baseline(args.reason)
        code = _evaluate()
    except SetupError as exc:
        print(f"Cannot verify: {exc}", file=sys.stderr)
        code = 2
    except Exception:  # A crash says nothing about quality, so it is not a regression.
        traceback.print_exc()
        print("Cannot verify: the evaluation crashed", file=sys.stderr)
        code = 2
    if code == 2 and METRICS.exists():
        return code  # Old results could not be deleted, so the next stage must not run.
    return 0 if getattr(args, "under_harness", False) else code



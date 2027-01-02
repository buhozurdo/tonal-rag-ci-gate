"""Runs the real ``tonal`` command on a copy of the repository."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
COPIED = ("corpus", "eval", "rag_gate", "harness.yaml", "requirements.lock")


@pytest.fixture
def repo(tmp_path):
    for name in COPIED:
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy(source, tmp_path / name)
    return tmp_path


def execute(repo, *argv, **extra_env):
    env = {k: v for k, v in os.environ.items() if k != "CI"}
    env["PYTHONPATH"] = str(repo)  # use the copy, not the installed checkout
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
    return subprocess.run(
        [sys.executable, "-m", *argv], cwd=repo, env={**env, **extra_env}, capture_output=True, text=True, timeout=60
    )


def tonal(repo):
    return execute(repo, "tonal_harness.cli", "run", "--local", "--deterministic")


def summary(repo):
    return (repo / ".tonal" / "rag-summary.md").read_text(encoding="utf-8")


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def test_exit_0_and_same_run_hash_when_nothing_changed(repo):
    first, second = tonal(repo), tonal(repo)
    assert first.returncode == 0, first.stdout + first.stderr
    assert first.stdout == second.stdout
    assert "RAG gate: passed" in summary(repo)


def test_exit_1_naming_degraded_cases_when_the_retriever_breaks(repo):
    edit(repo / "rag_gate" / "pipeline.py", "return results[:top_k]", "return results[-top_k:]")
    result = tonal(repo)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "direct-14" in result.stdout
    assert "RAG gate: regression" in summary(repo) and "| direct-14 |" in summary(repo)


def test_the_demo_shows_the_gate_catching_a_regression_and_leaves_the_repo_alone(repo):
    shutil.copy(ROOT / "demo.py", repo)
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    result = execute(repo, "demo")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[FAIL] recall@4" in result.stdout and "multi-02" in result.stdout
    assert "exit code 1" in result.stdout
    after = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    assert after == before


def test_the_demo_fails_when_the_gate_does_not_catch_the_change(repo):
    shutil.copy(ROOT / "demo.py", repo)
    gates = [{"metric": "groundedness", "min_score": 0.95}]
    (repo / "eval" / "gates.json").write_text(json.dumps(gates), encoding="utf-8")
    assert execute(repo, "demo").returncode == 1


def test_exit_2_when_the_dataset_changed_without_a_version_bump(repo):
    edit(repo / "eval" / "dataset.json", "What Python version does Tonal need?", "Which Python does Tonal need?")
    result = tonal(repo)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "version" in result.stderr


def test_exit_2_when_the_pipeline_crashes(repo):
    edit(repo / "rag_gate" / "pipeline.py", "return results[:top_k]", "raise RuntimeError('boom')")
    result = tonal(repo)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "boom" in result.stderr
    assert "cannot verify" in summary(repo)


def test_exit_2_when_installed_versions_differ_from_the_lockfile(repo):
    edit(repo / "requirements.lock", "rag-evaluation-framework==0.4.0", "rag-evaluation-framework==0.3.0")
    result = tonal(repo)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "rag-evaluation-framework 0.4.0" in result.stderr


def test_exit_2_when_a_library_cannot_be_imported(repo):
    (repo / "rag_evaluation.py").write_text("raise ImportError('broken install')", encoding="utf-8")
    result = tonal(repo)
    assert result.returncode == 2, result.stdout + result.stderr


def test_stale_results_are_never_reused(repo):
    assert tonal(repo).returncode == 0
    (repo / "eval" / "baseline.json").unlink()
    assert tonal(repo).returncode == 2
    assert "cannot verify" in summary(repo) and "passed" not in summary(repo)


def test_stale_results_are_never_reused_when_an_import_breaks(repo):
    assert tonal(repo).returncode == 0
    (repo / "rag_evaluation.py").write_text("raise ImportError('broken install')", encoding="utf-8")
    result = tonal(repo)
    assert result.returncode == 2, result.stdout + result.stderr


def test_a_baseline_changed_by_hand_is_rejected_with_the_reason_in_the_summary(repo):
    shutil.copy(repo / "eval" / "baseline.json", repo / "before.json")
    assert execute(repo, "rag_gate", "check-baseline", "--against", "before.json").returncode == 0
    edit(repo / "eval" / "baseline.json", '"mrr": 0.8033333333333332', '"mrr": 0.5')
    result = execute(repo, "rag_gate", "check-baseline", "--against", "before.json")
    assert result.returncode == 2
    assert "reason" in summary(repo)


def test_the_baseline_cannot_be_accepted_in_ci(repo):
    before = (repo / "eval" / "baseline.json").read_bytes()
    result = execute(repo, "rag_gate", "accept-baseline", "--reason", "because", CI="true")
    assert result.returncode == 2
    assert (repo / "eval" / "baseline.json").read_bytes() == before


@pytest.mark.parametrize("reason", ["", "  "])
def test_the_baseline_needs_a_real_reason(repo, reason):
    before = (repo / "eval" / "baseline.json").read_bytes()
    result = execute(repo, "rag_gate", "accept-baseline", "--reason", reason)
    assert result.returncode == 2
    assert (repo / "eval" / "baseline.json").read_bytes() == before


def test_accepting_a_baseline_records_the_reason(repo):
    assert execute(repo, "rag_gate", "accept-baseline", "--reason", "new corpus").returncode == 0
    baseline = json.loads((repo / "eval" / "baseline.json").read_text(encoding="utf-8"))
    assert baseline["metadata"]["reason"] == "new corpus"

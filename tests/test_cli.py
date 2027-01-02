"""Cases of the command line that are hard to produce with a real run."""

import sys
from pathlib import Path

from rag_gate import cli


def test_old_results_that_cannot_be_deleted_never_look_like_a_pass(tmp_path, monkeypatch):
    def locked(self, missing_ok=False):
        raise PermissionError("locked by another program")

    monkeypatch.chdir(tmp_path)
    cli.METRICS.parent.mkdir()
    cli.METRICS.write_text('{"gates": {"failed": 0}}', encoding="utf-8")
    monkeypatch.setattr(Path, "unlink", locked)
    monkeypatch.setattr(sys, "argv", ["rag-gate", "evaluate", "--under-harness"])
    assert cli.main() == 2


def test_a_summary_that_cannot_be_written_does_not_change_the_outcome(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    Path(".tonal").write_text("a file where the directory should be", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["rag-gate", "check-baseline", "--against", "missing.json"])
    assert cli.main() == 2
    assert "cannot load baseline" in capsys.readouterr().err

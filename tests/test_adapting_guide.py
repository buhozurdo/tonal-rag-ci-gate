"""Follows docs/adapting.md on a copy of the repository, using the code printed in the guide."""

import re
import shutil

from test_gate_end_to_end import ROOT, edit, execute, repo, tonal  # noqa: F401 (repo is a fixture)

GUIDE = ROOT / "docs" / "adapting.md"


def test_following_the_guide_gives_a_gate_that_passes_and_catches_a_regression(repo):  # noqa: F811
    shutil.copy(repo / "eval" / "baseline.json", repo / "old-baseline.json")
    for path in (repo / "corpus").glob("*.md"):
        path.unlink()

    files = re.findall(r"^`([\w/.]+)`:\n\n```\w+\n(.*?)^```$", GUIDE.read_text(encoding="utf-8"), re.M | re.S)
    assert [name for name, _ in files] == [
        "corpus/manual.md",
        "write_manifest.py",
        "eval/dataset.json",
        "rag_gate/pipeline.py",
        "eval/gates.json",
    ]
    for name, content in files:
        (repo / name).write_text(content, encoding="utf-8", newline="\n")

    assert execute(repo, "write_manifest").returncode == 0
    stale = tonal(repo)
    assert stale.returncode == 2, stale.stdout + stale.stderr

    accepted = execute(repo, "rag_gate", "accept-baseline", "--reason", "First run on our manual")
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr
    checked = execute(repo, "rag_gate", "check-baseline", "--against", "old-baseline.json")
    assert checked.returncode == 0, checked.stdout + checked.stderr
    passed = tonal(repo)
    assert passed.returncode == 0, passed.stdout + passed.stderr

    edit(repo / "rag_gate" / "pipeline.py", "reverse=True", "reverse=False")
    broken = tonal(repo)
    assert broken.returncode == 1, broken.stdout + broken.stderr

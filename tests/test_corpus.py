import json
import shutil
from pathlib import Path

import pytest

from rag_gate.corpus import load_corpus, split_sections
from rag_gate.errors import SetupError

ROOT = Path(__file__).resolve().parent.parent


def test_sections_get_stable_ids_from_their_headings():
    sections = split_sections("demo", "# Title\n\nIntro.\n\n## `Set up`: now!\n\nDo it.\n")
    assert [(s.id, s.content) for s in sections] == [
        ("demo#title", "# Title\n\nIntro."),
        ("demo#set-up-now", "# Set up: now!\n\nDo it."),
    ]


def test_repeated_headings_get_numbered_ids():
    ids = [s.id for s in split_sections("demo", "# A\n\none\n\n# A\n\ntwo\n")]
    assert ids == ["demo#a", "demo#a-1"]


def test_hash_lines_inside_code_fences_are_not_headings():
    sections = split_sections("demo", "# A\n\n```bash\n# a comment\nrun\n```\n")
    assert [s.id for s in sections] == ["demo#a"]
    assert "# a comment" in sections[0].content


def test_badge_lines_are_dropped():
    badge = "[![PyPI](https://img.shields.io/x.svg)](https://pypi.org)"
    assert split_sections("demo", f"# A\n\n{badge}\n\ntext\n")[0].content == "# A\n\ntext"


def test_headings_without_a_body_are_skipped():
    assert [s.id for s in split_sections("demo", "# A\n\n## B\n\ntext\n")] == ["demo#b"]


def test_committed_corpus_matches_its_manifest():
    assert {d.id.split("#")[0] for d in load_corpus(ROOT / "corpus")} == {"ai-rag", "rag-eval", "tonal"}


def test_undeclared_corpus_edit_is_a_setup_error(tmp_path):
    shutil.copytree(ROOT / "corpus", tmp_path / "corpus")
    with (tmp_path / "corpus" / "tonal.md").open("a", encoding="utf-8") as handle:
        handle.write("sneaky edit\n")
    with pytest.raises(SetupError, match="tonal.md"):
        load_corpus(tmp_path / "corpus")


def test_missing_manifest_is_a_setup_error(tmp_path):
    with pytest.raises(SetupError, match="manifest"):
        load_corpus(tmp_path)


def test_manifest_records_where_each_document_came_from():
    manifest = json.loads((ROOT / "corpus" / "manifest.json").read_text(encoding="utf-8"))
    for document in manifest["documents"]:
        assert document["repository"] and document["commit"] and document["tag"]


@pytest.mark.parametrize("documents", [None, [None], [], {}, ""])
def test_malformed_manifest_is_a_setup_error(tmp_path, documents):
    (tmp_path / "manifest.json").write_text(json.dumps({"documents": documents}), encoding="utf-8")
    with pytest.raises(SetupError, match="manifest"):
        load_corpus(tmp_path)


@pytest.mark.parametrize("block", ["````\n```\n# x\n```\n````", "~~~\n# x\nrun\n~~~"])
def test_long_and_tilde_fences_hide_headings(block):
    assert [s.id for s in split_sections("demo", f"# A\n\n{block}\n\n# B\n\ntext\n")] == ["demo#a", "demo#b"]


@pytest.mark.parametrize("line", ["    ```", "```literal```"])
def test_lines_that_only_look_like_fences_do_not_hide_headings(line):
    assert [s.id for s in split_sections("demo", f"# A\n\n{line}\n\n# B\n\ntext\n")] == ["demo#a", "demo#b"]


def test_numbered_ids_never_collide_with_a_real_heading():
    ids = [s.id for s in split_sections("demo", "# A\n\n1\n\n# A\n\n2\n\n# A-1\n\n3\n")]
    assert ids[:2] == ["demo#a", "demo#a-1"]
    assert len(set(ids)) == 3

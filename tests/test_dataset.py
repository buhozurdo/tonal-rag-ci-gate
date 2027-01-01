from collections import Counter
from pathlib import Path

import pytest

from rag_gate.corpus import load_corpus
from rag_gate.evaluation import load_dataset
from rag_gate.text import normalize

ROOT = Path(__file__).resolve().parent.parent
DATASET = load_dataset(ROOT / "eval" / "dataset.json")
SECTIONS = {d.id: normalize(d.content) for d in load_corpus(ROOT / "corpus")}


def test_dataset_has_the_promised_mix():
    assert Counter(c.metadata["kind"] for c in DATASET.cases) == {
        "direct": 18,
        "multi": 7,
        "unanswerable": 5,
    }


@pytest.mark.parametrize("case", DATASET.cases, ids=lambda c: c.id)
def test_expectations_are_backed_by_the_corpus(case):
    facts = case.metadata["expected_facts"]
    if case.metadata["kind"] == "unanswerable":
        assert not case.expected_doc_ids and not facts
        return
    assert len(case.expected_doc_ids) == (2 if case.metadata["kind"] == "multi" else 1)
    assert set(case.expected_doc_ids) <= SECTIONS.keys()
    assert facts
    for fact in facts:
        assert any(normalize(fact) in SECTIONS[d] for d in case.expected_doc_ids), fact

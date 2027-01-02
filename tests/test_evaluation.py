import json
from pathlib import Path

import pytest
from rag_evaluation import DatasetCase, EvaluationReport, GoldenDataset

from rag_gate.errors import SetupError
from rag_gate.evaluation import check_baseline_change, compare, evaluate, load_gates
from rag_gate.pipeline import NO_ANSWER, Answer

ANSWERABLE = DatasetCase(
    id="a",
    query="What color?",
    expected_doc_ids=["d#color"],
    metadata={"kind": "direct", "expected_facts": ["painted `green`", "hangs by the door"]},
)
UNANSWERABLE = DatasetCase(id="u", query="Who?", metadata={"kind": "unanswerable", "expected_facts": []})
DATASET = GoldenDataset(name="demo", version="1.0.0", cases=[ANSWERABLE, UNANSWERABLE])
GOOD = Answer("It is painted green and hangs by the door", ["d#color"], ["It is painted green and hangs by the door"])
ABSTAINED = Answer(NO_ANSWER, [], [])


def run(answers, dataset=DATASET) -> EvaluationReport:
    return evaluate(dataset, lambda query: answers[query])


def perfect():
    return run({"What color?": GOOD, "Who?": ABSTAINED})


def scores(report, case_id):
    return next(c.metrics for c in report.cases if c.case_id == case_id)


def write_gates(path: Path, gates) -> Path:
    path.write_text(json.dumps(gates), encoding="utf-8")
    return path


def gates(tmp_path, *items):
    return load_gates(write_gates(tmp_path / "gates.json", list(items)))


def test_perfect_answers_score_one_everywhere():
    summary = perfect().summary
    assert {m: summary[m] for m in ("recall@4", "mrr", "fact_recall", "abstention", "groundedness")} == {
        "recall@4": 1.0, "mrr": 1.0, "fact_recall": 1.0, "abstention": 1.0, "groundedness": 1.0
    }


def test_missing_facts_lower_fact_recall():
    partial = Answer("It is painted green", ["d#color"], ["It is painted green"])
    assert scores(run({"What color?": partial, "Who?": ABSTAINED}), "a")["fact_recall"] == 0.5


def test_answering_an_unanswerable_question_fails_abstention():
    invented = Answer("Alice did", ["d#x"], ["Bob"])
    metrics = scores(run({"What color?": GOOD, "Who?": invented}), "u")
    assert metrics["abstention"] == 0.0
    assert metrics["groundedness"] == 0.0


def test_abstaining_on_an_answerable_question_fails_abstention():
    assert scores(run({"What color?": ABSTAINED, "Who?": ABSTAINED}), "a")["abstention"] == 0.0


def test_reports_are_identical_for_identical_runs(monkeypatch):
    monkeypatch.setenv("HARNESS_AS_OF", "2027-01-01T00:00:00Z")
    assert perfect().model_dump_json() == perfect().model_dump_json()


def test_a_regression_names_the_degraded_case(tmp_path):
    worse = run({"What color?": ABSTAINED, "Who?": ABSTAINED})
    verdict = compare(worse, perfect(), gates(tmp_path, {"metric": "fact_recall", "max_regression": 0.02}))
    assert not verdict.gates.passed
    assert ("a", "fact_recall", 1.0, 0.0) in verdict.degraded
    assert {case for case, *_ in verdict.degraded} == {"a"}


def test_an_unchanged_run_passes(tmp_path):
    verdict = compare(perfect(), perfect(), gates(tmp_path, {"metric": "mrr", "min_score": 0.9, "max_regression": 0.0}))
    assert verdict.gates.passed and verdict.degraded == []


def test_a_baseline_from_another_dataset_version_is_rejected(tmp_path):
    newer = run({"What color?": GOOD, "Who?": ABSTAINED}, DATASET.model_copy(update={"version": "2.0.0"}))
    with pytest.raises(SetupError, match="1.0.0.*2.0.0|2.0.0.*1.0.0"):
        compare(newer, perfect(), gates(tmp_path, {"metric": "mrr", "min_score": 0.1}))


def test_editing_the_dataset_without_a_version_bump_is_rejected(tmp_path):
    edited = DATASET.model_copy(update={"cases": [ANSWERABLE]})
    with pytest.raises(SetupError, match="version"):
        compare(run({"What color?": GOOD}, edited), perfect(), gates(tmp_path, {"metric": "mrr", "min_score": 0.1}))


def accepted(reason, dataset=DATASET, answer=GOOD) -> EvaluationReport:
    report = run({"What color?": answer, "Who?": ABSTAINED}, dataset)
    report.metadata["reason"] = reason
    return report


def test_an_untouched_baseline_needs_no_new_reason():
    check_baseline_change(accepted("first"), accepted("first"))


def test_a_new_baseline_with_a_new_reason_is_accepted():
    check_baseline_change(accepted("first"), accepted("second", answer=ABSTAINED))


@pytest.mark.parametrize("reason", ["first", " first ", "", "  ", None, True])
def test_a_new_baseline_without_its_own_reason_is_rejected(reason):
    with pytest.raises(SetupError, match="reason"):
        check_baseline_change(accepted(" first "), accepted(reason, answer=ABSTAINED))


def test_a_new_baseline_cannot_hide_a_dataset_edit_without_a_version_bump():
    edited = ANSWERABLE.model_copy(update={"metadata": {"kind": "direct", "expected_facts": ["painted green"]}})
    dataset = DATASET.model_copy(update={"cases": [edited, UNANSWERABLE]})
    with pytest.raises(SetupError, match="version"):
        check_baseline_change(accepted("first"), accepted("second", dataset))
    renamed = dataset.model_copy(update={"name": "renamed"})
    with pytest.raises(SetupError, match="version"):
        check_baseline_change(accepted("first"), accepted("second", renamed))
    bumped = dataset.model_copy(update={"version": "1.1.0"})
    check_baseline_change(accepted("first"), accepted("second", bumped))


def test_a_gate_on_an_unknown_metric_is_a_setup_error(tmp_path):
    with pytest.raises(SetupError, match="recal@4"):
        compare(perfect(), perfect(), gates(tmp_path, {"metric": "recal@4", "min_score": 0.1}))


@pytest.mark.parametrize("content", [[], [{"metric": "mrr"}], {"metric": "mrr"}])
def test_unusable_gate_files_are_setup_errors(tmp_path, content):
    with pytest.raises(SetupError, match="gates"):
        load_gates(write_gates(tmp_path / "gates.json", content))

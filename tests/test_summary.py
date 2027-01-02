from rag_evaluation import QualityGate
from rag_evaluation.gates import GateResult, RegressionReport

from rag_gate.evaluation import Verdict
from rag_gate.summary import render_verdict

GATES = [QualityGate(metric="mrr", min_score=0.75, max_regression=0.03)]


def verdict(passed, degraded=(), score=0.8):
    result = GateResult(
        metric="mrr", passed=passed, current_score=score, baseline_score=0.8, delta=score - 0.8,
        reasons=[] if passed else ["Too low."],
    )
    return Verdict(RegressionReport(passed=passed, gates=[result]), list(degraded))


def test_a_pass_shows_score_baseline_change_and_floor():
    text = render_verdict(verdict(True), GATES)
    assert "RAG gate: passed" in text
    assert "| mrr | 0.8000 | 0.8000 | +0.0000 | 0.7500 | ✅ |" in text
    assert "Cases that got worse" not in text


def test_a_regression_shows_the_reason_and_the_cases():
    text = render_verdict(verdict(False, [("direct-14", "mrr", 1.0, 0.25)], score=0.5), GATES)
    assert "RAG gate: regression" in text
    assert "| mrr | 0.5000 | 0.8000 | -0.3000 | 0.7500 | 🛑 Too low. |" in text
    assert "| direct-14 | mrr | 1.0000 | 0.2500 |" in text


def test_missing_scores_do_not_break_the_table():
    result = GateResult(metric="mrr", passed=False, reasons=["Missing."])
    text = render_verdict(Verdict(RegressionReport(passed=False, gates=[result]), []), [QualityGate(metric="mrr", max_regression=0.1)])
    assert "| mrr | – | – | – | – | 🛑 Missing. |" in text

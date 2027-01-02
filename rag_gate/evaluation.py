"""Scores the pipeline on the golden dataset and compares it with the baseline."""

import hashlib
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import TypeAdapter
from rag_evaluation import (
    CallableMetric,
    DatasetCase,
    EvaluationReport,
    Evaluator,
    GoldenDataset,
    QualityGate,
    RAGResponse,
    evaluate_gates,
)
from rag_evaluation.gates import RegressionReport

from rag_gate.errors import SetupError
from rag_gate.pipeline import NO_ANSWER, TOP_K, Answer
from rag_gate.text import content_terms, normalize


@dataclass(frozen=True)
class Verdict:
    gates: RegressionReport
    degraded: list[tuple[str, str, float, float]]
    """Every score that dropped: (case id, metric, baseline, current)."""


def load_dataset(path: Path) -> GoldenDataset:
    try:
        return GoldenDataset.from_json(path)
    except (OSError, ValueError) as exc:
        raise SetupError(f"cannot load dataset {path.name}: {exc}") from exc


def load_baseline(path: Path) -> EvaluationReport:
    try:
        return EvaluationReport.from_json(path)
    except (OSError, ValueError) as exc:
        raise SetupError(f"cannot load baseline {path.name}: {exc}") from exc


def load_gates(path: Path) -> list[QualityGate]:
    try:
        gates = TypeAdapter(list[QualityGate]).validate_json(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise SetupError(f"cannot load gates from {path.name}: {exc}") from exc
    if not gates:
        raise SetupError(f"{path.name} defines no gates")
    return gates


def _fact_recall(case: DatasetCase, response: RAGResponse) -> float | None:
    """Share of the expected facts that the answer states."""
    facts = case.metadata["expected_facts"]
    if not facts:
        return None
    answer = normalize(response.answer)
    return sum(normalize(fact) in answer for fact in facts) / len(facts)


def _abstention(case: DatasetCase, response: RAGResponse) -> float:
    """1 when the pipeline says "I don't know" exactly when it should."""
    should_abstain = case.metadata["kind"] == "unanswerable"
    return float((response.answer == NO_ANSWER) == should_abstain)


def _groundedness(case: DatasetCase, response: RAGResponse) -> float | None:
    """Share of the answer's words found in the retrieved context. Lexical, not semantic."""
    if response.answer == NO_ANSWER:
        return None
    terms = content_terms(response.answer)
    return len(terms & content_terms(" ".join(response.contexts))) / len(terms) if terms else 0.0


def _digest(dataset: GoldenDataset) -> str:
    canonical = json.dumps(dataset.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def evaluate(dataset: GoldenDataset, ask: Callable[[str], Answer]) -> EvaluationReport:
    """Ask every question and score the answers. Same inputs, same report."""

    def respond(case: DatasetCase) -> RAGResponse:
        result = ask(case.query)
        return RAGResponse(
            case_id=case.id,
            retrieved_doc_ids=result.doc_ids,
            contexts=result.contexts,
            answer=result.answer,
        )

    evaluator = Evaluator(
        k_values=(TOP_K,),
        metrics=[
            CallableMetric("fact_recall", _fact_recall),
            CallableMetric("abstention", _abstention),
            CallableMetric("groundedness", _groundedness),
        ],
    )
    digest = _digest(dataset)
    report = evaluator.evaluate(
        dataset, respond, run_id=digest[:12], metadata={"dataset_sha256": digest}
    )
    as_of = os.environ.get("HARNESS_AS_OF")
    if as_of:
        report.created_at = datetime.fromisoformat(as_of)
    return report


def compare(
    report: EvaluationReport, baseline: EvaluationReport, gates: list[QualityGate]
) -> Verdict:
    """Apply the gates, refusing baselines that were measured on a different dataset."""
    ours = (report.dataset_name, report.dataset_version)
    theirs = (baseline.dataset_name, baseline.dataset_version)
    if ours != theirs:
        raise SetupError(
            f"baseline was measured on {' '.join(theirs)}, this run uses {' '.join(ours)}; "
            "accept a new baseline in a reviewed pull request"
        )
    if report.metadata["dataset_sha256"] != baseline.metadata.get("dataset_sha256"):
        raise SetupError("the dataset changed but its version did not; bump the version")
    unknown = sorted({gate.metric for gate in gates} - baseline.summary.keys())
    if unknown:
        raise SetupError(f"gates use metrics the baseline does not have: {', '.join(unknown)}")

    before = {case.case_id: case.metrics for case in baseline.cases}
    degraded = [
        (case.case_id, metric, old, case.metrics[metric])
        for case in report.cases
        for metric, old in before[case.case_id].items()
        if metric in case.metrics and case.metrics[metric] < old
    ]
    return Verdict(evaluate_gates(report, gates, baseline), degraded)


def check_baseline_change(before: EvaluationReport, after: EvaluationReport) -> None:
    """Refuse a new baseline that hides a dataset edit or does not explain itself."""
    same_version = before.dataset_version == after.dataset_version
    same_data = before.metadata.get("dataset_sha256") == after.metadata.get("dataset_sha256")
    if same_version and same_data and (before.summary, before.cases) == (after.summary, after.cases):
        return
    if same_version and not same_data:
        raise SetupError("the dataset changed but its version did not; bump the version")
    reason = after.metadata.get("reason")
    reason = reason.strip() if isinstance(reason, str) else ""
    if not reason or reason == str(before.metadata.get("reason", "")).strip():
        raise SetupError(
            "the baseline changed without a new reason; use rag-gate accept-baseline --reason"
        )

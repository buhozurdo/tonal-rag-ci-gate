"""Renders a run as Markdown, for the summary page of a GitHub Actions job."""

from collections.abc import Sequence

from rag_evaluation import QualityGate

from rag_gate.evaluation import Verdict


def _number(value: float | None, style: str = ".4f") -> str:
    return "–" if value is None else format(value, style)


def render_verdict(verdict: Verdict, gates: Sequence[QualityGate]) -> str:
    title = "✅ RAG gate: passed" if verdict.gates.passed else "🛑 RAG gate: regression"
    lines = [f"### {title}", "", "| Metric | Score | Baseline | Change | Floor | Result |", "|---|---|---|---|---|---|"]
    for gate, result in zip(gates, verdict.gates.gates, strict=True):
        outcome = "✅" if result.passed else f"🛑 {' '.join(result.reasons)}"
        lines.append(
            f"| {result.metric} | {_number(result.current_score)} | {_number(result.baseline_score)} "
            f"| {_number(result.delta, '+.4f')} | {_number(gate.min_score)} | {outcome} |"
        )
    if verdict.degraded:
        lines += ["", "**Cases that got worse**", "", "| Case | Metric | Baseline | Now |", "|---|---|---|---|"]
        lines += [f"| {case} | {metric} | {old:.4f} | {new:.4f} |" for case, metric, old, new in verdict.degraded]
    return "\n".join(lines) + "\n"

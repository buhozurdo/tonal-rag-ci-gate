"""Scores the pipeline on the golden dataset and compares it with the baseline."""

from pathlib import Path

from rag_evaluation import GoldenDataset

from rag_gate.errors import SetupError


def load_dataset(path: Path) -> GoldenDataset:
    try:
        return GoldenDataset.from_json(path)
    except (OSError, ValueError) as exc:
        raise SetupError(f"cannot load dataset {path.name}: {exc}") from exc

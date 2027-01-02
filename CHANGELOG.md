# Changelog

Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- CI runs the tests on Linux and Windows with Python 3.12 to 3.14, and fails if any combination gets different scores.
- A guide to adapt the gate to another RAG. A test follows its steps with the code printed in it.

## [0.2.0] - 2027-01-01

The gate runs on every pull request, and a demo shows it catching a regression.

### Added

- `demo.py`, which breaks the retriever in a temporary copy so you can watch the gate catch it.
- GitHub Actions workflow that runs the gate and the tests on every pull request, without secrets.
- Job summary with scores, changes and degraded cases, also when the gate fails or cannot verify.
- Warning in the job summary when a change touches the gate itself.
- `requirements-dev.lock`, which pins the test and build tools with hashes.
- `rag-gate check-baseline`, which rejects a new baseline without its own reason, or one that hides a dataset edit without a version bump.

## [0.1.0] - 2027-01-01

The gate runs locally, offline and without API keys.

### Added

- Corpus: READMEs of the three projects at fixed release tags, with a manifest of commits and hashes.
- Golden dataset 1.0.0: 18 direct questions, 7 that need two sections, and 5 the corpus cannot answer.
- Offline RAG pipeline on `ai-rag-common-framework`, with BM25 retrieval and an extractive generator.
- `rag-gate evaluate`, which scores the pipeline, applies the gates and names the degraded cases.
- `rag-gate accept-baseline`, which needs a reason and refuses to run in CI.
- `harness.yaml` contract with exit codes 0 (pass), 1 (regression) and 2 (cannot verify).
- First measured baseline and the thresholds calibrated from it.

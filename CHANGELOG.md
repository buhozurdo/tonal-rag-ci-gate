# Changelog

Versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - Unreleased

The gate runs locally, offline and without API keys.

### Added

- Corpus: READMEs of the three projects at fixed release tags, with a manifest of commits and hashes.
- Golden dataset 1.0.0: 18 direct questions, 7 that need two sections, and 5 the corpus cannot answer.
- Offline RAG pipeline on `ai-rag-common-framework`, with BM25 retrieval and an extractive generator.
- `rag-gate evaluate`, which scores the pipeline, applies the gates and names the degraded cases.
- `rag-gate accept-baseline`, which needs a reason and refuses to run in CI.
- `harness.yaml` contract with exit codes 0 (pass), 1 (regression) and 2 (cannot verify).
- First measured baseline and the thresholds calibrated from it.

<div align="center">

# Tonal

**A unified execution harness for Devs, DevOps, and DataOps, built around one declarative contract.**

*Define your stages once in `harness.yaml`, run them on your laptop or in CI, and get a `RunHash` that identifies exactly what was run.*

[![Version](https://img.shields.io/badge/version-0.2.1-blue.svg)](CHANGELOG.md) [![Python](https://img.shields.io/badge/python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE) [![Status](https://img.shields.io/badge/status-alpha-orange.svg)](#project-status)

[Quick Start](#quick-start) • [What It Does](#what-it-does-today) • [Contract Reference](#contract-reference-harnessyaml) • [Determinism](#determinism) • [Plugins](#built-in-plugins) • [Optional Packages](#optional-packages) • [Roadmap](#roadmap) • [Contributing](#contributing)

</div>

---

## Overview

**Tonal** is a small orchestration layer. A `harness.yaml` file describes the stages of a project (tests, contract checks, preflight checks, RAG evaluations, quality gates), and `tonal` runs them in order, either on the host (`--local`) or inside digest-pinned containers.

Tonal does not replace tools such as pytest, dbt, Terraform or Kubernetes. It runs them, checks their results, and records each run.

## Project Status

Tonal is **alpha** (version 0.2.1). The command-line interface and the contract format may still change between minor versions. Only the features listed under [What It Does Today](#what-it-does-today) are implemented; everything else is listed under [Roadmap](#roadmap).

## Requirements

* Python 3.12 or newer.
* PyYAML, installed automatically. It is the only runtime dependency.
* Docker, only for the container runner (the default). Images must already be present locally: Tonal runs them with `--pull never`.
* Git, only for the `jsonschema-changelog` plugin, which compares against a git ref.

---

## What It Does Today

| Area | Status in 0.2.1 |
| :--- | :--- |
| `harness.yaml` loader and validator | Implemented. `tonal validate` checks the schema, stage names and, when required, the lockfile. |
| Local runner | Implemented. `tonal run --local` runs stage commands on the host, without a shell. |
| Container runner | Implemented. Commands run in digest-pinned images through the Docker CLI. Default when `environment.runner` is not set. |
| Network isolation | Container runner only. `determinism.network: isolated` (the default) runs containers with `--network none`. The local runner cannot isolate the network. |
| Determinism settings | Implemented: `TZ=UTC`, `HARNESS_SEED`, `HARNESS_AS_OF`, and the `RunHash`. |
| Built-in plugins | `envcheck`, `secret-scanner`, `jsonmask`, `jsonschema-changelog`. Small standard-library checks (see [Built-in Plugins](#built-in-plugins)). |
| Quality gates | Implemented as the `rule-engine-mini` plugin with a built-in rule evaluator. |
| RAG evaluation | Implemented as the `rag-evaluation` plugin. The built-in scorer is lexical, not an LLM judgment. |
| Audit trail | Implemented. `logging.audit: audit-log` appends a JSON line per run to `.tonal/audit.jsonl`. Optional `tezca` backend. |

---

## Quick Start

### 1. Install

From a source checkout:

```powershell
pip install .
```

For development (adds pytest):

```powershell
pip install -e ".[dev]"
```

The package will also be available from PyPI as `tonal-harness` once it is published.

### 2. Write a contract

The following `harness.yaml` runs on the host and only needs files that exist in the project. Save it at the root of your project:

```yaml
version: "1.0"
project: "my-service"

determinism:
  enabled: true
  seed: 42
  timezone: "UTC"
  as_of: "2026-12-27T00:00:00Z"
  network: "isolated"
  require_lockfile: false # set to true in real projects; see below

environment:
  runner: local

stages:
  - name: preflight
    plugins: [envcheck, secret-scanner]
    config:
      required: [PATH]

  - name: rag-eval
    plugin: rag-evaluation
    config:
      dataset: tests/datasets/golden_qa.json
      thresholds:
        faithfulness: 0.8
        relevance: 0.8
      temperature: 0

  - name: quality-gate
    plugin: rule-engine-mini
    config:
      metrics: metrics.json
    rules:
      - "metrics.test_coverage >= 80"
      - "metrics.rag.faithfulness >= 0.8"

logging:
  audit: audit-log
```

In a real project, set `require_lockfile: true`, which means the project must contain one of the lockfiles Tonal knows (`uv.lock`, `poetry.lock`, `Pipfile.lock`, `requirements.lock`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `Cargo.lock`, `go.sum`).

The `rag-eval` stage reads `tests/datasets/golden_qa.json`, a JSON list of cases. The `quality-gate` stage reads `metrics.json`. Both are examples: create them, or remove the stages you do not need.

### 3. Validate and run

```powershell
# Check the contract without running anything
tonal validate

# Run every stage on the host, with the determinism environment enforced
tonal run --local --deterministic

# Run one stage
tonal run --local --stage rag-eval

# Run with a frozen clock (requires deterministic mode, see below)
tonal run --local --deterministic --as-of 2026-12-15T00:00:00Z

# Print the report as JSON
tonal run --local --json
```

Without `--local`, `tonal run` uses `environment.runner` from the contract, which defaults to `container`.

A run prints the `RunHash`, the runner, and each stage's status:

```text
RunHash: <64 hex characters>
Runner: local
Deterministic: yes
[passed] preflight (envcheck: 1 variable(s) set; secret-scanner: no secrets found)
[passed] rag-eval (rag-evaluation: faithfulness=1.000 (n=1), relevance=1.000 (n=1))
[passed] quality-gate (rule-engine-mini: 2 rule(s) passed)
Result: passed
```

Exit codes: `0` when every selected stage passed (or was skipped), `1` when a stage failed, `2` when the request is invalid (bad contract, unknown stage or plugin, unsupported runner).

---

## Contract Reference (`harness.yaml`)

Unknown keys are rejected by `tonal validate`. The sections below list what each key does today.

### `determinism`

| Key | Type | Effect |
| :--- | :--- | :--- |
| `enabled` | bool | When true, the determinism environment is enforced for every run, as if `--deterministic` were passed. |
| `seed` | int | Exported as `HARNESS_SEED`. Default `0`. |
| `timezone` | `"UTC"` | Exported as `TZ=UTC`. Any other value is rejected. |
| `as_of` | ISO-8601 timestamp with `Z` or an offset | Exported as `HARNESS_AS_OF`. Overridden by `--as-of`. Tonal does not freeze the clock itself: programs must read `HARNESS_AS_OF`. |
| `network` | `isolated` or `allowed` | `isolated` runs container stages with `--network none`. Ignored by the local runner. |
| `require_lockfile` | bool | Fails validation when no known lockfile exists next to the contract. It checks presence only, not content. |
| `sort_json_keys` | bool | Accepted by the validator. Tonal always serialises its own JSON in canonical form. |

Determinism settings are enforced when `determinism.enabled` is true or `--deterministic` is passed. Without either, `--as-of` has no effect.

### `environment`

| Key | Effect |
| :--- | :--- |
| `runner` | `container` (default) or `local`. Overridden by `--local`. |
| `hermetic`, `secrets` | Validated, but not applied yet. See [Roadmap](#roadmap). |

### `stages`

Each stage needs a `name` and at least one of `plugin`, `plugins` or `commands`. Stages run in the order listed, and the run stops at the first failed stage. Within a stage, plugins run before commands.

| Key | Effect |
| :--- | :--- |
| `name` | Unique stage name, used with `--stage`. |
| `plugin` / `plugins` | Built-in plugin names to run. A failing plugin fails the stage. |
| `config` | Mapping passed to each plugin. |
| `rules` | List of quality-gate rules, passed to the `rule-engine-mini` plugin and included in the `RunHash`. |
| `commands` | Shell-free command lines, split with `shlex`. Each stage stops at its first failing command. |
| `image` | Required for container stages with `commands`. Must be pinned by digest: `name:tag@sha256:<64 hex characters>`. |
| `profile` | Accepted as a label. It has no effect yet. |

A stage with neither `commands` nor `plugins` is reported as `skipped`.

With the container runner, commands run in the stage's image with the project mounted at `/workspace`, `--pull never`, and the determinism environment passed with `-e`. For example:

```yaml
  - name: test-unit
    image: python:3.12-slim@sha256:<64-hex-digest-of-the-image>
    commands:
      - pytest tests/unit --cov=src --cov-report=json
```

### `logging`

| Key | Effect |
| :--- | :--- |
| `audit` | `audit-log` appends one record per run. Any other value is rejected. |
| `audit_backend` | `jsonl` (default) or `tezca`. See [Optional Packages](#optional-packages). |
| `sanitizer` | Accepted as a string, but not applied yet. Tonal does not sanitize logs. |

---

## Determinism

Tonal's goal is that the same inputs produce the same result. Each run computes a **RunHash**:

```text
RunHash = SHA256(code + variables + lockfile + seed + rules)
```

* **code**: SHA-256 over every file under the contract directory, by relative path, excluding `.git`, `__pycache__`, `.pytest_cache`, `.venv` and `.tonal`.
* **variables**: the determinism environment (`TZ`, `HARNESS_SEED`, `HARNESS_AS_OF` when enforced) and the digest of each container image.
* **lockfile**: SHA-256 of the first known lockfile found in the contract directory (empty if none).
* **seed**: `determinism.seed`.
* **rules**: the `rules` of the selected stages.

The hash is computed from canonical JSON (sorted keys, fixed separators), so key order and whitespace do not change it. Two runs with the same RunHash have the same inputs, and the audit record makes that comparison possible. Tonal does not yet verify that their outputs match.

What Tonal enforces today:

| Source of variation | What Tonal does |
| :--- | :--- |
| Timezone | Sets `TZ=UTC` for stage processes in deterministic mode. |
| Randomness | Exports `HARNESS_SEED`. Your code must read it. |
| Clock | Exports `HARNESS_AS_OF` in deterministic mode. Your code must read it. |
| Dependencies | Container images are checked to be pinned by digest and pulled with `--pull never`. Lockfiles are checked for presence only. |
| Network | Container stages run with `--network none` when `network: isolated`. Local runs are not isolated. |
| JSON ordering | Hashes and audit records use canonical JSON. |

---

## Built-in Plugins

The built-in plugins use only the Python standard library. They are deliberately small: they cover the contract-level behaviour, not everything the matching ecosystem package does.

| Plugin | What it checks | Config |
| :--- | :--- | :--- |
| `envcheck` | Fails when a listed environment variable is unset or empty. | `required: [NAME, ...]` |
| `secret-scanner` | Fails when a project file contains a likely credential (AWS access key id, GitHub token, private key, or a quoted `api_key`/`secret`/`token`/`password` assignment). Reports file and line, never the value. Skips files over 1 MB and excluded directories. | none |
| `jsonmask` | Fails when a sensitive key in a JSON file is not masked as `"***"`. | `paths: [glob, ...]`, `fields: [name, ...]` |
| `jsonschema-changelog` | Compares the JSON schema at `schema_path` with the version at `base_ref` (git). Fails on removed properties, changed types, removed enum values, or new required fields. | `base_ref: origin/main`, `schema_path: path/to/schema.json` |
| `rule-engine-mini` | Quality gate. Evaluates the stage's `rules` against a JSON metrics file. A missing metric fails. | `metrics: metrics.json` (default), `engine: builtin` or `package` |
| `rag-evaluation` | Scores a golden dataset for faithfulness and relevance, and fails when a mean is below its threshold. | `dataset`, `thresholds`, `backend`, `judge`, `temperature: 0` |

### Quality-gate rules

A rule is `<dotted.path> <op> <number>`, with `op` one of `>=`, `<=`, `==`, `!=`, `>`, `<`. The path is looked up in the top level of the metrics file, so the first segment is a top-level key:

```json
{
  "metrics": {
    "test_coverage": 86.5,
    "rag": { "faithfulness": 0.91 }
  },
  "contracts": { "breaking_changes": 0 }
}
```

With that file, the rules `metrics.test_coverage >= 80` and `contracts.breaking_changes == 0` pass.

### RAG evaluation

The dataset is a JSON list of cases:

```json
[
  {
    "id": "q1",
    "question": "What is the capital of France?",
    "answer": "The capital of France is Paris.",
    "contexts": ["Paris is the capital of France."]
  }
]
```

* **`builtin` backend (default)**: deterministic lexical scores with no model. *Faithfulness* is the share of the answer's content words that appear in the contexts. *Relevance* is the share of the question's content words that the answer mentions. These are cheap regression checks. They are not an LLM judgment of answer quality.
* **`rag-evaluation-framework` backend**: uses the optional package (extra `rag`) and a judge that you provide as `judge: "module:callable"`. The callable takes a prompt and returns text. Tonal does not pick a model provider. It requires `temperature: 0`.

Scores are cached in `.tonal/cache/rag-eval.json`, keyed by a SHA-256 of the metric, backend, judge and case content, so a repeated run returns the same numbers.

---

## Optional Packages

Install only what you use. The base install has no optional dependencies.

| Extra | Installs | What it enables |
| :--- | :--- | :--- |
| `rules` | [`rule-engine-mini`](https://github.com/buhozurdo/rule-engine-mini) | `engine: package` in the `rule-engine-mini` plugin. Rules are evaluated by the package instead of the built-in evaluator. |
| `rag` | [`rag-evaluation-framework`](https://github.com/buhozurdo/rag-evaluation-framework) | The `rag-evaluation-framework` backend of the `rag-evaluation` plugin, with a judge you provide. |
| `audit` | [`tezca`](https://github.com/buhozurdo/tezca) | `logging.audit_backend: tezca`. Records each run as an event in a hash-chained ledger at `.tonal/audit.db`. |
| `security`, `contracts` | nothing yet | Reserved. They are installable but currently empty. |
| `all` | `rules`, `rag`, `security`, `contracts`, `audit` | Everything above. |
| `dev` | pytest | Running the test suite. |

Example:

```powershell
pip install ".[rules,rag,audit]"
```

The `audit` backend `tezca` records its own timestamp, even for deterministic runs. The default `jsonl` backend omits the timestamp in deterministic runs, so identical runs write identical lines.

---

## Roadmap

Planned or not yet implemented. None of these work in 0.2.1:

* `environment.hermetic` and `environment.secrets` (Vault and cloud secret providers): validated, not applied.
* `logging.sanitizer`: accepted, not applied. Log sanitization is not implemented.
* `stage.profile`: accepted as a label only.
* Freezing the clock inside the process (today Tonal only exports `HARNESS_AS_OF`).
* Backfill support for DataOps pipelines.
* Network isolation for the local runner.
* Recording rule decisions in the audit trail (today it records stage outcomes, the RunHash, the runner and the exit code).
* Verifying that runs with the same RunHash produce the same outputs.
* LLM-judged RAG metrics in the built-in backend.
* Metric generation: Tonal reads `metrics.json` but does not produce it. Your coverage or test step must write it.
* Ecosystem integrations beyond the optional extras: `ai-rag-common-framework` is not used by the code yet.
* The `security` and `contracts` extras.
* The PyPI packages `envcheck`, `jsonmask` and `jsonschema-changelog` are not used. Tonal ships its own built-in versions of these plugins. `secret-scanner` and `audit-log` are not separate packages.

---

## Contributing

Contributions are welcome. To add a plugin or improve the Core:

1. Keep the Core free of heavy dependencies. Integrations with third-party packages belong in optional extras.
2. Avoid circular dependencies: Tonal consumes ecosystem packages, not the other way around.
3. Include hermetic, deterministic tests with your PR. Run them with `pytest`.

---

## License

Distributed under the **MIT** license. See [`LICENSE`](LICENSE) for details.

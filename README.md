# tonal-rag-ci-gate

**Your RAG got worse. Your tests didn't notice. This gate does.**

A small, friendly example of a deterministic regression gate for RAG systems in CI: a golden dataset goes in, answers get scored against a committed
baseline, and the check on the pull request fails when quality drops. No API keys, no network, no LLM judge in the PR path — same input, same result, on your machine and in CI.

> 🚧 **Heads up:** this example is being built in the open. The gate works today,
> locally and on every pull request. The optional nightly run is still to come (see
> [Where this is going](#where-this-is-going)). Star or watch the repo if you
> want to follow along.

## The problem, in 30 seconds

You tweak a prompt. Or the chunk size. Or you swap the embedding model. Every unit test passes, you merge, and two weeks later someone notices the answers got vaguer, or started inventing things. RAG quality regresses silently — that's the whole problem this repo exists to catch.

The fix is boring in the best way: keep a small set of questions with known good answers in the repo, score your pipeline against them on every PR, and fail the build when the score drops below a floor you agreed on, or regresses more than a little versus the last accepted baseline.

## What you'll see here

Three small open-source projects, each doing one job:

| Piece | What it does here |
|---|---|
| [`ai-rag-common-framework`](https://github.com/buhozurdo/ai-rag-common-framework) | The RAG pipeline under test: indexes the corpus, retrieves context, answers |
| [`rag-evaluation-framework`](https://github.com/buhozurdo/rag-evaluation-framework) | The judge: scores each answer, compares against the baseline, applies the gates |
| [`tonal-harness`](https://github.com/buhozurdo/tonal-harness) | The conductor: reads one `harness.yaml` contract, runs the checks deterministically, returns an exit code CI understands |

The corpus is the documentation of those same three projects, so the example explains itself. The dataset mixes direct questions, questions that need two
fragments combined, and a few the corpus simply can't answer — because a good RAG should say "I don't know" instead of making something up, and we measure that too.

```mermaid
flowchart LR
    Q[30 golden questions] --> R[ai-rag answers]
    R --> E[rag-eval scores<br/>vs baseline]
    E --> T[tonal-harness<br/>applies the contract]
    T -->|exit 0| OK[✅ merge]
    T -->|exit 1| NO[🛑 regression, PR blocked]
    T -->|exit 2| FIX[⚠️ can't verify, fix your inputs]
```

Exit codes are part of the deal: `0` pass, `1` real regression, `2` something is off with the setup itself (wrong dataset version, broken config). A gate that can't tell those apart isn't much of a gate.

## Try it

You need Python 3.12 or newer. CI runs the tests on Linux and Windows with Python 3.12, 3.13 and 3.14, and the scores must be identical on all of them. Clone, install the pinned versions in a virtual environment, run:

```bash
git clone https://github.com/buhozurdo/tonal-rag-ci-gate
cd tonal-rag-ci-gate
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.lock
pip install --no-deps -e .
tonal run --local --deterministic
```

```text
Quality Gates: PASSED
  [PASS] recall@4: 0.8400 (delta +0.0000)
  [PASS] mrr: 0.8033 (delta +0.0000)
  [PASS] fact_recall: 0.6600 (delta +0.0000)
  [PASS] abstention: 0.9333 (delta +0.0000)
  [PASS] groundedness: 1.0000 (delta +0.0000)
```

To run the tests too, install `requirements-dev.lock` the same way and run `pytest`.

Those scores are not flattering, and that's on purpose. The pipeline is BM25 search plus a generator that quotes sentences instead of calling an LLM, so it misses some questions. We kept the questions and committed the real numbers: a gate needs an honest baseline, not a perfect one.

| Metric | What it asks |
|---|---|
| `recall@4` | Did the right sections come back? |
| `mrr` | How high up was the first right one? |
| `fact_recall` | Does the answer state the expected facts? |
| `abstention` | Does it say "I don't know" exactly when it should? |
| `groundedness` | Are the answer's words in the retrieved text? Lexical, and always 1 for a generator that only quotes. It earns its place when you plug in a real one. |

Floors and allowed drops live in [`eval/gates.json`](eval/gates.json). A drop of up to 0.03 is tolerated, which is less than one case going from right to wrong.

Did the scores change for a good reason? Accept them locally, commit the new baseline and explain it in the PR:

```bash
rag-gate accept-baseline --reason "Why the new scores are acceptable"
```

## Watch it fail

A gate you never see fail is just a decoration, so break it on purpose:

```bash
python demo.py
```

The demo copies the repo to a temporary folder, makes the chunks smaller there and runs the gate on the copy. Your files stay as they are. This is the real output, with some of the degraded cases left out:

```text
Before the change, the gate passes.
Now someone makes the chunks smaller: chunk_size=1200 becomes chunk_size=200.

Quality Gates: FAILED
  [FAIL] recall@4: 0.7600 (delta -0.0800) -> Score 0.7600 is below minimum threshold 0.8000.; Regression -0.0800 exceeds allowed drop -0.0300.
  [PASS] mrr: 0.7933 (delta -0.0100)
  [PASS] fact_recall: 0.6800 (delta +0.0200)
  [FAIL] abstention: 0.9000 (delta -0.0333) -> Regression -0.0333 exceeds allowed drop -0.0300.
  [PASS] groundedness: 1.0000 (delta +0.0000)
Degraded cases:
  direct-02: recall@4 1.0000 -> 0.0000
  ...
  multi-02: fact_recall 1.0000 -> 0.0000
  multi-02: abstention 1.0000 -> 0.0000
  ...
Result: failed

The gate returned exit code 1: caught.
```

It looks like a harmless tweak, and `fact_recall` even goes up. But the right sections stop coming back for several questions, and the gate names them.

## On every pull request

[`.github/workflows/rag-gate.yml`](.github/workflows/rag-gate.yml) runs the same command on every PR, with read-only permissions and no secrets, so it also works on PRs from forks. The job summary shows each metric next to its baseline and its floor, names the cases that got worse, and says why when the gate cannot verify.

Before scoring, it compares the baseline with the one on the target branch. A new baseline needs a new reason, and a dataset edit needs a new version, even if the baseline was regenerated to match.

A failed check only stops a merge if the branch requires it. In your repository, add `Quality gate` and `Tests` as required status checks for `main`.

One limit to know about: the check runs the code, thresholds and workflow of the pull request itself, so a PR that loosens the gate is judged by the looser gate. The job summary lists those files when they change, and a person has to review them. If you accept PRs from people you don't trust, also require an approval for them, for example with a `CODEOWNERS` file.

## The rules of this gate

- **The baseline only moves in a reviewed PR.** CI never regenerates it. If the numbers changed, a human explains why the new ones are acceptable.
- **Dataset changes bump the version.** Comparing against a baseline from a different dataset is rejected, not silently averaged away.
- **PR checks stay offline and fast.** Pinned versions, fixed seed, in-memory store, target under 3 minutes. A slow gate gets disabled; a disabled gate catches nothing.
- **Live judging happens on a schedule, not on every PR.** An optional nightly run can use a real model as judge and open an issue if quality drifts. The PR gate uses a deterministic scorer — less semantic depth, but reproducible, free, and honest about the trade-off.

## Make it yours

You don't need our pipeline to use the pattern. Keep a golden dataset and a baseline in your repo, score offline on every PR, judge live on a schedule, and write down in one contract what "quality didn't regress" means for your team. Swap in your own retriever and generator; the evaluator and the harness only care whether the answers got worse.

The [adaptation guide](docs/adapting.md) does it step by step with a small example: corpus, questions, retriever, thresholds and tests.

Good first adaptations: your product docs as corpus, questions from real support tickets (anonymized!), and thresholds calibrated from your first honest run — not copied from ours.

## Where this is going

- [x] Scaffolding: corpus snapshot, 30-case dataset, offline pipeline
- [x] First run, thresholds calibrated from measured numbers, baseline committed
- [x] GitHub Actions workflow with a readable report summary on every PR
- [x] The break-it demo, with real gate output in this README
- [ ] Optional nightly live evaluation

Issues and ideas are welcome, especially nasty golden questions: the cases where your RAG confidently invents an answer are exactly the ones that belong in a dataset like this.

## License

Apache License 2.0 — see [LICENSE](LICENSE). Use it, fork it, adapt it.

---

Built by [Búho Zurdo](https://github.com/buhozurdo) — deterministic, evaluable and auditable AI systems, with a soft spot for regulated industries.

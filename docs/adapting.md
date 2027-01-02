# Adapt this gate to your own RAG

This guide replaces our corpus, questions, retriever and thresholds with yours. The example is the manual of a small coffee machine. The test suite follows these same steps with the code printed here, so they work.

Start from a copy of this repository, installed as the [README](../README.md#try-it) explains.

## 1. Replace the corpus

Delete our files from `corpus/` and add yours as Markdown. Each section with text becomes one document, and its id is the file's id plus the heading: `manual#cleaning`.

`corpus/manual.md`:

```markdown
# Coffee machine manual

## Water tank

The water tank holds 1.2 litres. Use filtered water.

## Cleaning

Descale the machine every 90 days. Empty the drip tray daily.

## Warranty

The warranty lasts 24 months from the purchase date.
```

The manifest records the hash of each file, so nobody edits the corpus without it showing. Write it with this script, and run `python write_manifest.py` again whenever a document changes.

`write_manifest.py`:

```python
import hashlib
import json
from pathlib import Path

corpus = Path("corpus")
documents = [
    {"id": path.stem, "path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    for path in sorted(corpus.glob("*.md"))
]
text = json.dumps({"documents": documents}, indent=2) + "\n"
(corpus / "manifest.json").write_text(text, encoding="utf-8", newline="\n")
print(f"{len(documents)} documents")
```

Keep our `.gitattributes`. It stops Git from changing line endings on Windows, which would change the hashes.

## 2. Write your questions

Three are enough to see it work. Aim for 30 or more before you trust the scores: with few questions, each one moves the average a lot.

`eval/dataset.json`:

```json
{
  "name": "coffee-machine-golden",
  "version": "2.0.0",
  "description": "Questions about the coffee machine manual.",
  "cases": [
    {
      "id": "direct-01",
      "query": "How much water does the tank hold?",
      "expected_doc_ids": ["manual#water-tank"],
      "metadata": { "kind": "direct", "expected_facts": ["1.2 litres"] }
    },
    {
      "id": "direct-02",
      "query": "How often should I descale the machine?",
      "expected_doc_ids": ["manual#cleaning"],
      "metadata": { "kind": "direct", "expected_facts": ["every 90 days"] }
    },
    {
      "id": "unanswerable-01",
      "query": "Which colours are sold in Japan?",
      "expected_doc_ids": [],
      "metadata": { "kind": "unanswerable", "expected_facts": [] }
    }
  ]
}
```

- `expected_facts` are short phrases copied from the corpus. The answer has to contain them, ignoring case and Markdown.
- `kind` is `direct`, `multi` (needs two sections) or `unanswerable`. Only `unanswerable` changes the scoring: there, the right answer is "I don't know".
- **Change `version` too, even though the name is new.** If the questions change and the version doesn't, the pull request check stops with exit code 2.

## 3. Plug in your retriever

The gate only needs these names from `rag_gate/pipeline.py`:

| Name | What it is |
|---|---|
| `Pipeline(documents)` | Builds your index. Each document has an `id` and a `content` |
| `.ask(question)` | Returns an `Answer` with the text, the ids found (best first) and the retrieved texts |
| `NO_ANSWER` | The exact text your pipeline returns when it doesn't know |
| `TOP_K` | How many sections you retrieve. It is part of a metric's name: 2 here means `recall@2` |

This one ranks sections by the words they share with the question and quotes the best one.

`rag_gate/pipeline.py`:

```python
from dataclasses import dataclass

from rag_gate.text import content_terms

NO_ANSWER = "I cannot find the answer in the provided documents."
TOP_K = 2


@dataclass(frozen=True)
class Answer:
    answer: str
    doc_ids: list[str]
    contexts: list[str]


class Pipeline:
    def __init__(self, documents):
        self._documents = sorted(documents, key=lambda d: d.id)

    def ask(self, question: str) -> Answer:
        terms = content_terms(question)

        def score(document):
            return len(terms & content_terms(document.content))

        # sorted() keeps the order by id when scores are equal, so results never vary.
        found = sorted(self._documents, key=score, reverse=True)[:TOP_K]
        return Answer(
            answer=found[0].content if score(found[0]) else NO_ANSWER,
            doc_ids=[d.id for d in found],
            contexts=[d.content for d in found],
        )
```

Three things to watch:

- **Same input, same result.** Break ties explicitly, fix your seeds and don't depend on the order of a `set`.
- **No network.** An embedding model has to run locally, from pinned files. If you add a library, pin it in `pyproject.toml` and regenerate `requirements.lock` with its hashes.
- **A generator that calls an LLM doesn't belong in this gate.** It needs a key and its answers vary. Gate your retriever here with a generator that quotes, and judge the real model on a schedule.

Our word matching in `rag_gate/text.py` is for English: its stopwords are English and it ignores accented letters. For another language, change `content_terms` first.

## 4. Set the thresholds from your own run

`eval/gates.json`:

```json
[
  { "metric": "recall@2", "min_score": 0.90, "max_regression": 0.03 },
  { "metric": "fact_recall", "min_score": 0.90, "max_regression": 0.03 },
  { "metric": "abstention", "min_score": 0.90, "max_regression": 0.03 }
]
```

Save your first scores as the baseline, then look at them:

```bash
rag-gate accept-baseline --reason "First run on our manual"
rag-gate evaluate
```

Set each `min_score` a little below what you measured. Don't copy our numbers, and don't drop the questions that fail: a low honest score is a useful baseline. Keep `max_regression` below the weight of one question, which is 1 divided by the number of questions.

## 5. Check that it passes, and that it can fail

```bash
tonal run --local --deterministic
```

It should end with exit code 0. Now break your retriever on purpose: in the example, change `reverse=True` to `reverse=False` and run it again. It should end with exit code 1 and name the questions that got worse. If it still passes, your questions or thresholds are too easy. Undo the change when you finish.

## 6. Update what describes our example

Some of our tests check our corpus and our retriever, so they fail after these changes. That is expected:

| File | What to do |
|---|---|
| `tests/test_pipeline.py` | Replace it with tests for your retriever |
| `tests/test_dataset.py` | Change the expected number of questions of each kind. Keep the other test: it checks that every expected fact is in your corpus |
| `tests/test_corpus.py` | Change the file names, and remove the test about where each document came from unless you record that too |
| `tests/test_evaluation.py` | Change `recall@4` to your `TOP_K` |
| `tests/test_gate_end_to_end.py` and `demo.py` | They edit our pipeline, one of our questions and our baseline by replacing exact text, and the tests expect `recall@4` and cases such as `direct-14` and `multi-02`. Use text, metrics and case ids of yours |
| `tests/test_adapting_guide.py` | Delete it together with this guide |

Run the whole suite with `pytest` until it passes, then open a pull request. The first one replaces our baseline with yours, and the job summary will list the files of the gate that changed. That is expected: review them, and make `Quality gate` and `Tests` required checks for `main`.

"""Loads the corpus snapshot and cuts it into one document per Markdown section."""

import hashlib
import json
import re
from pathlib import Path

from common_framework import Document

from rag_gate.errors import SetupError

_BADGE = re.compile(r"^\[?!\[")
_FENCE = re.compile(r"^ {0,3}(`{3,}(?!.*`)|~{3,})(.*)$")
_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$")


def _slug(heading: str) -> str:
    """GitHub-style anchor for a heading."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).strip().replace(" ", "-")


def split_sections(doc_id: str, markdown: str) -> list[Document]:
    """Return one document per heading, with ids such as ``tonal#quick-start``."""
    sections: list[tuple[str, list[str]]] = []
    open_fence = ""
    for line in markdown.splitlines():
        in_fence = bool(open_fence)
        fence = _FENCE.match(line)
        if fence and not open_fence:
            open_fence = fence.group(1)
        elif fence and fence.group(1).startswith(open_fence) and not fence.group(2).strip():
            open_fence = ""
        match = None if in_fence else _HEADING.match(line)
        if match:
            sections.append((match.group(1).replace("`", ""), []))
        elif sections and (in_fence or not _BADGE.match(line)):
            sections[-1][1].append(line)

    used: set[str] = set()
    documents = []
    for heading, lines in sections:
        slug = base = _slug(heading)
        count = 0
        while slug in used:
            count += 1
            slug = f"{base}-{count}"
        used.add(slug)
        body = "\n".join(lines).strip()
        if body:
            documents.append(Document(id=f"{doc_id}#{slug}", content=f"# {heading}\n\n{body}"))
    return documents


def load_corpus(corpus_dir: Path) -> list[Document]:
    """Load every document in ``manifest.json``, refusing files that differ from it."""
    try:
        manifest = json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
        if not manifest["documents"]:
            raise SetupError("the corpus manifest lists no documents")
        documents = []
        for entry in manifest["documents"]:
            content = (corpus_dir / entry["path"]).read_bytes()
            if hashlib.sha256(content).hexdigest() != entry["sha256"]:
                raise SetupError(f"corpus file {entry['path']} does not match its manifest hash")
            documents.extend(split_sections(entry["id"], content.decode("utf-8")))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SetupError(f"cannot load the corpus manifest or its files: {exc}") from exc
    return documents

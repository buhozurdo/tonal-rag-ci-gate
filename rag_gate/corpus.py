"""Loads the corpus snapshot and cuts it into one document per Markdown section."""

import hashlib
import json
import re
from pathlib import Path

from common_framework import Document

from rag_gate.errors import SetupError

_BADGE = re.compile(r"^\[?!\[")
_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$")


def _slug(heading: str) -> str:
    """GitHub-style anchor for a heading."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).strip().replace(" ", "-")


def split_sections(doc_id: str, markdown: str) -> list[Document]:
    """Return one document per heading, with ids such as ``tonal#quick-start``."""
    sections: list[tuple[str, list[str]]] = []
    in_fence = False
    for line in markdown.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        match = None if in_fence else _HEADING.match(line)
        if match:
            sections.append((match.group(1).replace("`", ""), []))
        elif sections and (in_fence or not _BADGE.match(line)):
            sections[-1][1].append(line)

    seen: dict[str, int] = {}
    documents = []
    for heading, lines in sections:
        slug = _slug(heading)
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        body = "\n".join(lines).strip()
        if body:
            section_id = f"{doc_id}#{slug}" + (f"-{count}" if count else "")
            documents.append(Document(id=section_id, content=f"# {heading}\n\n{body}"))
    return documents


def load_corpus(corpus_dir: Path) -> list[Document]:
    """Load every document in ``manifest.json``, refusing files that differ from it."""
    try:
        manifest = json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
        documents = []
        for entry in manifest["documents"]:
            content = (corpus_dir / entry["path"]).read_bytes()
            if hashlib.sha256(content).hexdigest() != entry["sha256"]:
                raise SetupError(f"corpus file {entry['path']} does not match its manifest hash")
            documents.extend(split_sections(entry["id"], content.decode("utf-8")))
    except (OSError, ValueError, KeyError) as exc:
        raise SetupError(f"cannot load the corpus manifest or its files: {exc}") from exc
    return documents

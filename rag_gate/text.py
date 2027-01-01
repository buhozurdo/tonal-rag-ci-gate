"""Small text helpers shared by the generator, the scorer and the dataset checks."""

import re

_STOPWORDS = frozenset(
    "a an and any are as at be by can do does for from has have how i in into is it its many much my "
    "of on or per should that the their them they this to under use was what when where which while "
    "who why will with you your".split()
)


def normalize(text: str) -> str:
    """Lowercase, reduce Markdown links, emphasis and code to their text, collapse whitespace."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return " ".join(re.sub(r"\*\*|`", "", text).lower().split())


def content_terms(text: str) -> set[str]:
    """Meaningful words of ``text``, with a plural "s" removed so "scores" matches "score"."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {
        word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word
        for word in words
        if word not in _STOPWORDS
    }

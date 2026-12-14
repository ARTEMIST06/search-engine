"""Offline corpus loading.

The bundled ``sample_corpus/`` directory lets the whole pipeline
(index -> search -> serve) run and be tested with no internet access.
Each ``.txt`` file is one document: first line is the title, the rest
is the body.
"""

import os

from .index import InvertedIndex

SAMPLE_CORPUS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "sample_corpus",
)


def load_directory(index: InvertedIndex, directory: str) -> int:
    """Index every ``.txt`` file in ``directory``; return the count added."""
    added = 0
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".txt"):
            continue
        path = os.path.join(directory, name)
        with open(path, encoding="utf-8") as fh:
            content = fh.read().strip()
        if not content:
            continue
        title, _, body = content.partition("\n")
        index.add_document(url=f"sample://{name}", title=title.strip(),
                           text=body.strip())
        added += 1
    return added


def build_sample_index() -> InvertedIndex:
    index = InvertedIndex()
    load_directory(index, SAMPLE_CORPUS_DIR)
    return index

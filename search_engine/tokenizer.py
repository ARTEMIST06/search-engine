"""Text tokenization: turning raw text into indexable terms.

The same tokenizer is used for documents *and* queries — that symmetry is
essential, otherwise a query term would never match the indexed form of
the same word.

Pipeline: lowercase -> extract alphanumeric word tokens -> drop stopwords.
There is deliberately no stemming (``run`` and ``running`` are different
terms); see the README's limitations section.
"""

import re

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Very common English words that carry almost no ranking signal. Removing
# them shrinks the index and stops queries like "the python" being
# dominated by "the".
STOPWORDS = frozenset("""
a an and are as at be by for from has have he her his i in is it its
of on or she that the their they this to was we were will with you your
""".split())


def tokenize(text: str, remove_stopwords: bool = True) -> list[str]:
    """Split ``text`` into lowercase terms.

    >>> tokenize("The Quick, brown FOX! 42")
    ['quick', 'brown', 'fox', '42']
    """
    tokens = _TOKEN_RE.findall(text.lower())
    if remove_stopwords:
        tokens = [t for t in tokens if t not in STOPWORDS]
    return tokens

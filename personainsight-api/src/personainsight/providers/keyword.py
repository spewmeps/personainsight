"""BM25 for GaussDB installations without the DataVec text score operator."""

import math
import re
from collections import Counter
from heapq import nsmallest


def _tokens(text):
    for token in re.findall(r"[\u3400-\u9fff]+|[a-z0-9_]+", text.casefold()):
        if token[0].isascii():
            yield token
        else:
            yield from token
            for i in range(len(token) - 1):
                yield token[i : i + 2]


def rank_bm25(rows, query, limit):
    # Corpus statistics are scoped to the same owner, time and metadata
    # predicates as vector search. Retain only frequencies of query terms.
    terms = set(_tokens(query))
    if not terms or limit <= 0:
        return []
    count = length = 0
    df = Counter()
    matches = []
    for key, body in rows:
        frequencies = Counter(_tokens(body))
        size = sum(frequencies.values())
        count += 1
        length += size
        relevant = {term: frequencies[term] for term in terms.intersection(frequencies)}
        if relevant:
            df.update(relevant.keys())
            matches.append((key, size, relevant))
    if not matches:
        return []
    avg = length / count
    idf = {
        term: math.log1p((count - freq + 0.5) / (freq + 0.5))
        for term, freq in df.items()
    }

    def score(size, frequencies):
        k1, b = 1.2, 0.75
        norm = k1 * (1 - b + b * size / avg)
        return sum(
            idf[t] * freq * (k1 + 1) / (freq + norm) for t, freq in frequencies.items()
        )

    return nsmallest(
        limit,
        ((key, score(size, freq)) for key, size, freq in matches),
        key=lambda row: (-row[1], row[0]),
    )

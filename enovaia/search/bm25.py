import math
from collections import Counter
from collections.abc import Sequence

K1 = 1.2
B = 0.75


class BM25Index:
    def __init__(self, documents: Sequence[Sequence[str]]) -> None:
        self._term_frequencies = [Counter(document) for document in documents]
        self._lengths = [len(document) for document in documents]
        total_length = sum(self._lengths)
        self._average_length = total_length / len(documents) if total_length else 1.0
        document_frequencies = Counter(term for document in documents for term in set(document))
        total = len(documents)
        self._idf = {
            term: math.log(1 + (total - frequency + 0.5) / (frequency + 0.5))
            for term, frequency in document_frequencies.items()
        }

    def _score(self, query: Sequence[str], position: int) -> float:
        frequencies = self._term_frequencies[position]
        length_norm = K1 * (1 - B + B * self._lengths[position] / self._average_length)
        return sum(
            self._idf[term] * frequencies[term] * (K1 + 1) / (frequencies[term] + length_norm)
            for term in dict.fromkeys(query)
            if term in frequencies
        )

    def scores(self, query: Sequence[str]) -> list[float]:
        return [self._score(query, position) for position in range(len(self._lengths))]

    def rank(self, query: Sequence[str]) -> list[int]:
        scores = self.scores(query)
        return sorted(range(len(scores)), key=lambda position: scores[position], reverse=True)

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import islice

from enovaia.data import Case, CatalogEntry, normalize_lawsuit
from enovaia.search.bm25 import BM25Index
from enovaia.search.cleaning import clean
from enovaia.search.tokenizer import tokenize

MAIN_K = 4
SLOTS = 1
CATALOG_DEPTH = 5
MAX_SUPPORT = 10


class Slot(StrEnum):
    BM25 = "bm25"
    RARE_OBF = "rare_obf"


@dataclass(frozen=True)
class Precedent:
    case: Case
    slot: Slot


def _catalog_text(entry: CatalogEntry) -> str:
    return f"{entry.description}. {entry.guidance}"


class PrecedentSearch:
    def __init__(self, cases: Sequence[Case], catalog: Mapping[str, CatalogEntry]) -> None:
        self._cases = cases
        self._catalog_codes = tuple(catalog)
        self._removable_codes = frozenset(catalog)
        self._case_index = BM25Index([self._tokens(case.ruling) for case in cases])
        self._catalog_index = BM25Index(
            [self._tokens(_catalog_text(entry)) for entry in catalog.values()]
        )

    def _tokens(self, text: str) -> list[str]:
        return tokenize(clean(text, self._removable_codes))

    def _ranked_cases(self, query: list[str], lawsuit: str) -> list[Case]:
        ranking = (self._cases[position] for position in self._case_index.rank(query))
        return [case for case in ranking if case.lawsuit != lawsuit]

    def _top_catalog_codes(self, query: list[str]) -> list[str]:
        ranking = self._catalog_index.rank(query)[:CATALOG_DEPTH]
        return [self._catalog_codes[position] for position in ranking]

    def _rare_obf_cases(self, query: list[str], ranked: list[Case]) -> Iterator[Case]:
        covered = {obf for case in ranked[:MAIN_K] for obf in case.obfs}
        support = Counter(obf for case in ranked for obf in case.obfs)
        for code in self._top_catalog_codes(query):
            if code not in covered and 0 < support[code] <= MAX_SUPPORT:
                yield next(case for case in ranked if code in case.obfs)

    def select_slotted_precedents(self, ruling: str, lawsuit: str) -> list[Precedent]:
        query = self._tokens(ruling)
        ranked = self._ranked_cases(query, normalize_lawsuit(lawsuit))
        rare_cases = list(islice(self._rare_obf_cases(query, ranked), SLOTS))
        fallback = [case for case in ranked[MAIN_K:] if case not in rare_cases]
        slot_precedents = [Precedent(case, Slot.RARE_OBF) for case in rare_cases] + [
            Precedent(case, Slot.BM25) for case in fallback[:SLOTS]
        ]
        main_precedents = [Precedent(case, Slot.BM25) for case in ranked[:MAIN_K]]
        return main_precedents + slot_precedents[:SLOTS]

    def select_precedents(self, ruling: str, lawsuit: str) -> list[Case]:
        return [precedent.case for precedent in self.select_slotted_precedents(ruling, lawsuit)]

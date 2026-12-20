import re
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from enovaia.data import Case, CatalogEntry
from enovaia.generation.answer import ModelAnswer, ModelIndication
from enovaia.search.cleaning import clean

WHITESPACE = re.compile(r"\s+")
PAIRS = (("208", "209"), ("617", "618"), ("619", "679"))
PARTNERS = {code: partner for pair in PAIRS for code, partner in (pair, pair[::-1])}
PAIR_JUSTIFICATION = (
    "Completa o par com a {code}: os dois códigos do par são sempre indicados juntos."
)
HIGH_BAND_VOTES = 4
MEDIUM_BAND_VOTES = 2
SUGGESTION_VOTES = 3


class Band(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


BAND_ORDER = tuple(Band)


@dataclass(frozen=True)
class Indication:
    code: str
    description: str
    justification: str
    confidence: int | None
    excerpt: str | None
    votes: int
    band: Band
    completed_pair: bool = False

    @property
    def without_precedent(self) -> bool:
        return self.votes == 0


@dataclass(frozen=True)
class Suggestion:
    code: str
    description: str
    votes: int


@dataclass(frozen=True)
class CheckedAnswer:
    indications: tuple[Indication, ...]
    suggestions_to_check: tuple[Suggestion, ...]
    orders: tuple[str, ...]
    abstained: bool
    abstention_reason: str | None
    unknown_codes: tuple[str, ...]


def _band(votes: int) -> Band:
    if votes >= HIGH_BAND_VOTES:
        return Band.HIGH
    if votes >= MEDIUM_BAND_VOTES:
        return Band.MEDIUM
    return Band.LOW


def _normalized(text: str) -> str:
    return WHITESPACE.sub(" ", text).strip().casefold()


def _quoted(excerpt: str, ruling: str) -> str | None:
    quote = _normalized(excerpt)
    return excerpt if quote and quote in ruling else None


def _from_model(
    item: ModelIndication, entry: CatalogEntry, ruling: str, votes: Counter[str]
) -> Indication:
    return Indication(
        code=entry.code,
        description=entry.description,
        justification=item.justification,
        confidence=item.confidence,
        excerpt=_quoted(item.excerpt, ruling),
        votes=votes[entry.code],
        band=_band(votes[entry.code]),
    )


def _completed_partner(
    indication: Indication, entry: CatalogEntry, votes: Counter[str]
) -> Indication:
    return Indication(
        code=entry.code,
        description=entry.description,
        justification=PAIR_JUSTIFICATION.format(code=indication.code),
        confidence=None,
        excerpt=indication.excerpt,
        votes=votes[entry.code],
        band=_band(votes[entry.code]),
        completed_pair=True,
    )


def partner_in_catalog(code: str, catalog: Collection[str]) -> str | None:
    partner = PARTNERS.get(code)
    return partner if partner in catalog else None


def _with_pairs(
    indications: Mapping[str, Indication],
    catalog: Mapping[str, CatalogEntry],
    votes: Counter[str],
) -> list[Indication]:
    completed = []
    for indication in indications.values():
        completed.append(indication)
        partner = partner_in_catalog(indication.code, catalog)
        if partner and partner not in indications:
            completed.append(_completed_partner(indication, catalog[partner], votes))
    return completed


def _suggestions(
    indications: Sequence[Indication], catalog: Mapping[str, CatalogEntry], votes: Counter[str]
) -> list[Suggestion]:
    indicated = {indication.code for indication in indications}
    left_out = [
        code
        for code, count in votes.items()
        if count >= SUGGESTION_VOTES and code not in indicated and code in catalog
    ]
    return [
        Suggestion(code, catalog[code].description, votes[code])
        for code in sorted(left_out, key=lambda code: (-votes[code], code))
    ]


def check_answer(
    answer: ModelAnswer,
    ruling: str,
    precedents: Sequence[Case],
    catalog: Mapping[str, CatalogEntry],
) -> CheckedAnswer:
    orders = tuple(answer.orders)
    if answer.abstained:
        return CheckedAnswer((), (), orders, True, answer.abstention_reason, ())
    cleaned_ruling = _normalized(clean(ruling, catalog))
    votes = Counter(code for precedent in precedents for code in precedent.obfs)
    indications: dict[str, Indication] = {}
    unknown_codes: list[str] = []
    for item in answer.indications:
        code = item.code.strip()
        if code not in catalog:
            unknown_codes.append(code)
        elif code not in indications:
            indications[code] = _from_model(item, catalog[code], cleaned_ruling, votes)
    by_band = sorted(
        _with_pairs(indications, catalog, votes),
        key=lambda indication: BAND_ORDER.index(indication.band),
    )
    return CheckedAnswer(
        indications=tuple(by_band),
        suggestions_to_check=tuple(_suggestions(by_band, catalog, votes)),
        orders=orders,
        abstained=False,
        abstention_reason=None,
        unknown_codes=tuple(unknown_codes),
    )

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from enovaia.data import Case, CatalogEntry
from enovaia.generation.answer import ModelAnswer, ModelIndication
from enovaia.search.cleaning import clean

WHITESPACE = re.compile(r"\s+")
PAIRS = (("208", "209"), ("617", "618"), ("619", "679"))
PARTNERS = {code: partner for pair in PAIRS for code, partner in (pair, pair[::-1])}
PAIR_JUSTIFICATION = (
    "Completa o par com a {code}: os dois códigos do par são sempre indicados juntos."
)


@dataclass(frozen=True)
class Indication:
    code: str
    description: str
    justification: str
    confidence: int | None
    excerpt: str | None
    completed_pair: bool = False


@dataclass(frozen=True)
class CheckedAnswer:
    indications: tuple[Indication, ...]
    unknown_codes: tuple[str, ...]


def _normalized(text: str) -> str:
    return WHITESPACE.sub(" ", text).strip().casefold()


def _quoted(excerpt: str, ruling: str) -> str | None:
    quote = _normalized(excerpt)
    return excerpt if quote and quote in ruling else None


def _from_model(item: ModelIndication, entry: CatalogEntry, ruling: str) -> Indication:
    return Indication(
        code=entry.code,
        description=entry.description,
        justification=item.justification,
        confidence=item.confidence,
        excerpt=_quoted(item.excerpt, ruling),
    )


def _completed_partner(indication: Indication, entry: CatalogEntry) -> Indication:
    return Indication(
        code=entry.code,
        description=entry.description,
        justification=PAIR_JUSTIFICATION.format(code=indication.code),
        confidence=None,
        excerpt=indication.excerpt,
        completed_pair=True,
    )


def _with_pairs(
    indications: Mapping[str, Indication], catalog: Mapping[str, CatalogEntry]
) -> list[Indication]:
    completed = []
    for indication in indications.values():
        completed.append(indication)
        partner = PARTNERS.get(indication.code)
        if partner and partner not in indications and partner in catalog:
            completed.append(_completed_partner(indication, catalog[partner]))
    return completed


def check_answer(
    answer: ModelAnswer,
    ruling: str,
    precedents: Sequence[Case],
    catalog: Mapping[str, CatalogEntry],
) -> CheckedAnswer:
    cleaned_ruling = _normalized(clean(ruling, catalog))
    indications: dict[str, Indication] = {}
    unknown_codes: list[str] = []
    for item in answer.indications:
        code = item.code.strip()
        if code not in catalog:
            unknown_codes.append(code)
        elif code not in indications:
            indications[code] = _from_model(item, catalog[code], cleaned_ruling)
    return CheckedAnswer(tuple(_with_pairs(indications, catalog)), tuple(unknown_codes))

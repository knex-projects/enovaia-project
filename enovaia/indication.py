import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from enovaia.data import Case, CatalogEntry
from enovaia.generation.answer import ModelAnswer, ModelIndication
from enovaia.search.cleaning import clean

WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class Indication:
    code: str
    description: str
    justification: str
    confidence: int | None
    excerpt: str | None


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
    return CheckedAnswer(tuple(indications.values()), tuple(unknown_codes))

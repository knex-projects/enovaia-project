import re
from collections.abc import Collection

LAWSUIT_NUMBER = re.compile(r"\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}")
AMOUNT_IN_REAIS = re.compile(r"R\$\s*\d[\d.,]*", re.IGNORECASE)
AMOUNT_PLACEHOLDER = "valor"
LOOSE_NUMBER = re.compile(r"\b\d{3,}\b")


def _remove_catalog_codes(text: str, catalog_codes: Collection[str]) -> str:
    return LOOSE_NUMBER.sub(
        lambda match: " " if match.group() in catalog_codes else match.group(), text
    )


def clean(text: str, catalog_codes: Collection[str]) -> str:
    without_lawsuit = LAWSUIT_NUMBER.sub(" ", text)
    without_amounts = AMOUNT_IN_REAIS.sub(f" {AMOUNT_PLACEHOLDER} ", without_lawsuit)
    return _remove_catalog_codes(without_amounts, catalog_codes)

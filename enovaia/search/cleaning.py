import re
from collections.abc import Collection

LAWSUIT_NUMBER = re.compile(r"\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}")
AMOUNT_IN_REAIS = re.compile(r"R\$\s*\d[\d.,]*", re.IGNORECASE)
AMOUNT_PLACEHOLDER = "valor"
WHITESPACE = re.compile(r"\s+")
MIN_CODE_LENGTH = 3


def _remove_catalog_codes(text: str, catalog_codes: Collection[str]) -> str:
    codes = sorted(code for code in catalog_codes if len(code) >= MIN_CODE_LENGTH)
    if not codes:
        return text
    loose_code = rf"(?<!\d)(?<!\d[.,/-])(?:{'|'.join(codes)})(?!\d)(?![.,/-]\d)"
    return re.sub(loose_code, " ", text)


def clean(text: str, catalog_codes: Collection[str]) -> str:
    without_lawsuit = LAWSUIT_NUMBER.sub(" ", text)
    without_amounts = AMOUNT_IN_REAIS.sub(f" {AMOUNT_PLACEHOLDER} ", without_lawsuit)
    without_codes = _remove_catalog_codes(without_amounts, catalog_codes)
    return WHITESPACE.sub(" ", without_codes).strip()

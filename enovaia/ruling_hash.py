import hashlib
import re
import unicodedata

LAWSUIT_NUMBER = re.compile(r"\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}")
AMOUNT_IN_REAIS = re.compile(r"R\$\s*\d[\d.,]*", re.IGNORECASE)
AMOUNT_PLACEHOLDER = " valor "
WHITESPACE = re.compile(r"\s+")


def _without_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _normalized(ruling: str) -> str:
    without_lawsuit = LAWSUIT_NUMBER.sub(" ", ruling)
    without_amounts = AMOUNT_IN_REAIS.sub(AMOUNT_PLACEHOLDER, without_lawsuit)
    return WHITESPACE.sub(" ", _without_accents(without_amounts).lower()).strip()


def ruling_hash(ruling: str) -> str:
    return hashlib.sha256(_normalized(ruling).encode("utf-8")).hexdigest()

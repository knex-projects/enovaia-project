import re
import unicodedata

import snowballstemmer
from snowballstemmer.basestemmer import BaseStemmer

WORD = re.compile(r"[a-zà-ÿ]+")
STOPWORDS = frozenset(
    {
        "a",
        "o",
        "as",
        "os",
        "um",
        "uma",
        "uns",
        "umas",
        "de",
        "do",
        "da",
        "dos",
        "das",
        "em",
        "no",
        "na",
        "nos",
        "nas",
        "por",
        "para",
        "pelo",
        "pela",
        "pelos",
        "pelas",
        "com",
        "e",
        "ou",
        "que",
        "se",
        "ao",
        "aos",
        "este",
        "esta",
        "esse",
        "essa",
        "isto",
        "isso",
        "aquele",
        "aquela",
        "seu",
        "sua",
        "seus",
        "suas",
        "the",
    }
)
NEGATIONS = frozenset({"nao", "sem", "nem", "nunca", "jamais"})
MIN_TOKEN_LENGTH = 2


def _fold(word: str) -> str:
    decomposed = unicodedata.normalize("NFD", word)
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def _token(word: str, stemmer: BaseStemmer) -> str | None:
    folded = _fold(word)
    if folded in NEGATIONS:
        return folded
    if folded in STOPWORDS or len(folded) < MIN_TOKEN_LENGTH:
        return None
    return _fold(stemmer.stemWord(word))


def tokenize(text: str) -> list[str]:
    stemmer = snowballstemmer.stemmer("portuguese")
    tokens = (_token(word, stemmer) for word in WORD.findall(text.lower()))
    return [token for token in tokens if token is not None]

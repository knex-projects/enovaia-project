from enovaia.search.tokenizer import tokenize


def test_words_are_lowercased_stemmed_and_unaccented() -> None:
    assert tokenize("Suspensão ENERGIA") == ["suspensa", "energ"]


def test_stopwords_are_dropped() -> None:
    assert tokenize("religação da unidade para o autor") == ["relig", "unidad", "autor"]


def test_negations_are_kept_without_stemming() -> None:
    assert tokenize("Não suspender, nunca cortar") == ["nao", "suspend", "nunca", "cort"]


def test_single_letter_words_are_dropped() -> None:
    assert tokenize("item b do pedido") == ["item", "ped"]


def test_digits_and_punctuation_split_words() -> None:
    assert tokenize("multa: R$ 500,00/dia") == ["mult", "dia"]

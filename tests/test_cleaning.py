from enovaia.search.cleaning import clean
from enovaia.search.tokenizer import tokenize

CATALOG_CODES = {"12", "208", "617"}


def test_lawsuit_number_is_removed() -> None:
    text = "Autos 0001234-56.2024.8.12.0001. Religue-se."

    assert clean(text, CATALOG_CODES) == "Autos . Religue-se."


def test_amounts_in_reais_become_a_placeholder() -> None:
    text = "multa de R$ 1.500,00 por dia e R$500"

    assert tokenize(clean(text, CATALOG_CODES)) == tokenize("multa de valor por dia e valor")


def test_loose_catalog_codes_with_three_or_more_digits_are_removed() -> None:
    text = "cumpra a OBF 617 e o item 12, não a 999"

    assert clean(text, CATALOG_CODES) == "cumpra a OBF e o item 12, não a 999"


def test_catalog_code_inside_a_formatted_number_is_kept() -> None:
    text = "fatura de 1.208,50 do processo 617/2024"

    assert clean(text, CATALOG_CODES) == text


def test_catalog_code_glued_to_letters_is_removed() -> None:
    assert clean("cumpra a OBF208.", CATALOG_CODES) == "cumpra a OBF ."


def test_whitespace_is_collapsed_and_trimmed() -> None:
    text = "  Concedo a tutela:\n\n(i) religue a energia;\t e\n(ii) abstenha-se.  "

    assert clean(text, CATALOG_CODES) == (
        "Concedo a tutela: (i) religue a energia; e (ii) abstenha-se."
    )


def test_text_is_only_trimmed_without_catalog_codes() -> None:
    assert clean(" religue a 208 ", set()) == "religue a 208"


def test_amount_matching_a_catalog_code_stays_an_amount() -> None:
    assert tokenize(clean("pague R$ 617,00", CATALOG_CODES)) == tokenize("pague valor")


def test_amounts_in_reais_are_replaced_regardless_of_case() -> None:
    assert tokenize(clean("multa de r$ 500,00", CATALOG_CODES)) == tokenize("multa de valor")


def test_amount_glued_to_a_word_becomes_a_separate_token() -> None:
    assert tokenize(clean("pagar multaR$ 500,00", CATALOG_CODES)) == tokenize("pagar multa valor")

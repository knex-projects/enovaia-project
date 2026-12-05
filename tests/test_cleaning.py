from enovaia.search.cleaning import clean

CATALOG_CODES = {"12", "208", "617"}


def test_lawsuit_number_is_removed() -> None:
    text = "Autos 0001234-56.2024.8.12.0001. Religue-se."

    assert clean(text, CATALOG_CODES) == "Autos  . Religue-se."


def test_amounts_in_reais_become_a_placeholder() -> None:
    text = "multa de R$ 1.500,00 por dia e R$500"

    assert clean(text, CATALOG_CODES) == "multa de valor por dia e valor"


def test_loose_catalog_codes_with_three_or_more_digits_are_removed() -> None:
    text = "cumpra a OBF 617 e o item 12, não a 999"

    assert clean(text, CATALOG_CODES) == "cumpra a OBF   e o item 12, não a 999"


def test_amount_matching_a_catalog_code_stays_an_amount() -> None:
    assert clean("pague R$ 617,00", CATALOG_CODES) == "pague valor"

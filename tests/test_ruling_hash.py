from enovaia.ruling_hash import ruling_hash


def test_hash_ignores_case_accents_and_spacing():
    assert ruling_hash(" Religue a ENERGIA  já,\nsob pena de multa.") == ruling_hash(
        "religue a energia ja, sob pena de multa."
    )


def test_hash_ignores_the_lawsuit_number():
    assert ruling_hash("Nos autos 0001234-56.2024.8.12.0001, religue-se.") == ruling_hash(
        "Nos autos 09999991120238120002, religue-se."
    )


def test_hash_treats_every_amount_as_the_same_value():
    assert ruling_hash("Multa diária de R$ 500,00.") == ruling_hash("Multa diária de r$1.000,50.")


def test_different_rulings_have_different_hashes():
    assert ruling_hash("Religue a energia.") != ruling_hash("Pague a multa.")

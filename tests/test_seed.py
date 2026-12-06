import pytest

from enovaia.database import create_schema
from enovaia.seed import seed

CATALOG_ROWS = [
    ("Código", "Descrição", "Detalhamento Simplificado"),
    (208, "Religar a unidade", "Restabelecer o fornecimento"),
    (209, "Abster-se de suspender", "Não suspender o fornecimento"),
    (617, "Pagar multa", "Multa por descumprimento"),
    (618, "Pagar multa já vencida", "Multa acumulada"),
    (619, "Devolver em dobro", "Repetição do indébito"),
    (679, "Devolver de forma simples", "Restituição simples"),
]

TEST_CASE_RULING = "Texto sigiloso do caso de teste."

LABELED_ROWS = [
    ("ID", "PROCESSO", "TIPO DA DECISÃO", "Dispostivo da decisão", "Indicação de OBF esperada"),
    (10, "0001111-11.2024.8.12.0001", "Liminar", "Religue a energia.", "208 - Religar"),
    (24, "0002222-22.2024.8.12.0002", "Liminar", "Religue a energia.", "208 - R\n209 - A"),
    (31, "0003333-33.2024.8.12.0003", "Sentença", "Pague a multa diária.", "617 - Multa"),
    (40, "0004444-44.2024.8.12.0004", "Sentença", TEST_CASE_RULING, "619 - Devolver"),
]

SPLIT = {"seed": 42, "test_share": 0.3, "dev": ["10", "24", "31"], "test": ["40"]}


@pytest.fixture
def seeded(connection, write_data_files):
    create_schema(connection)
    seed(connection, *write_data_files(CATALOG_ROWS, LABELED_ROWS, SPLIT))
    return connection


def column(connection, query: str) -> list:
    return [row[0] for row in connection.execute(query)]


def test_seed_saves_every_dev_case_and_leaves_case_10_out_of_the_active_cases(seeded):
    assert column(seeded, "SELECT external_id FROM cases ORDER BY id") == ["10", "24", "31"]
    assert column(seeded, "SELECT external_id FROM active_cases ORDER BY id") == ["24", "31"]


def test_seed_records_a_seed_version_and_a_conflict_version_by_energisa(seeded):
    versions = seeded.execute("SELECT reason, author FROM base_version ORDER BY id").fetchall()

    assert versions == [("seed", "energisa"), ("conflict", "energisa")]


def test_seed_blocks_the_lawsuits_of_the_test_cases(seeded):
    assert column(seeded, "SELECT lawsuit FROM blocked_lawsuit") == ["00044444420248120004"]


def test_seed_never_writes_a_test_case(seeded):
    assert TEST_CASE_RULING not in column(seeded, "SELECT ruling FROM cases")
    assert "00044444420248120004" not in column(seeded, "SELECT lawsuit FROM cases")


def test_seed_saves_the_catalog_with_its_pairs_and_exclusion(seeded):
    relations = seeded.execute("SELECT code_a, code_b, kind FROM obf_relation").fetchall()

    assert len(column(seeded, "SELECT code FROM obf")) == len(CATALOG_ROWS) - 1
    assert set(relations) == {
        ("208", "209", "pair"),
        ("617", "618", "pair"),
        ("619", "679", "pair"),
        ("618", "679", "exclusive"),
    }

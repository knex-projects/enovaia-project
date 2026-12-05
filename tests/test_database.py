import psycopg
import pytest

from enovaia.config import get_settings
from enovaia.data import Case, CatalogEntry
from enovaia.database import (
    create_schema,
    load_active_cases,
    save_cases,
    save_catalog,
    save_version,
)

CATALOG = {
    "208": CatalogEntry("208", "Religar a unidade", "Restabelecer o fornecimento"),
    "209": CatalogEntry("209", "Abster-se de suspender", "Não cortar a energia"),
    "617": CatalogEntry("617", "Pagar multa", "Multa por descumprimento"),
}

RECONNECTION = Case("x1", "111", "Liminar", "Religue a energia.", frozenset({"208", "209"}))
FINE = Case("x2", "222", "Sentença", "Pague a multa diária.", frozenset({"617"}))

TABLES = {
    "obf",
    "obf_relation",
    "cases",
    "case_obf",
    "base_version",
    "base_change",
    "blocked_lawsuit",
    "suggestion",
    "suggestion_precedent",
    "suggestion_obf",
}


def test_database_accepts_connections():
    with psycopg.connect(get_settings().database_url) as connection:
        result = connection.execute("SELECT 1").fetchone()

    assert result == (1,)


def test_schema_creates_the_ten_tables_and_the_active_cases_view(connection):
    create_schema(connection)

    relations = connection.execute(
        "SELECT table_name, table_type FROM information_schema.tables"
        " WHERE table_schema = current_schema()"
    ).fetchall()

    assert dict(relations) == {
        **dict.fromkeys(TABLES, "BASE TABLE"),
        "active_cases": "VIEW",
    }


@pytest.fixture
def base(connection):
    create_schema(connection)
    save_catalog(connection, CATALOG, pairs=(), exclusions=())
    return connection


def content(cases: list[Case]) -> list[tuple]:
    return [(case.lawsuit, case.decision_type, case.ruling, case.obfs) for case in cases]


def test_cases_added_in_a_version_are_read_back_as_active_cases(base):
    case_ids = save_cases(base, [RECONNECTION, FINE], source="seed", author="energisa")
    save_version(base, reason="seed", author="energisa", added=case_ids)

    active = load_active_cases(base)

    assert content(active) == content([RECONNECTION, FINE])
    assert [case.case_id for case in active] == [str(case_id) for case_id in case_ids]


def test_case_without_obfs_is_read_back_with_an_empty_set(base):
    human_review = Case("x3", "333", "Despacho", "Intime-se.", frozenset())
    case_ids = save_cases(base, [human_review], source="seed", author="energisa")
    save_version(base, reason="seed", author="energisa", added=case_ids)

    assert content(load_active_cases(base)) == content([human_review])


def test_removed_case_leaves_the_active_cases(base):
    reconnection_id, fine_id = save_cases(base, [RECONNECTION, FINE], "seed", "energisa")
    save_version(base, reason="seed", author="energisa", added=[reconnection_id, fine_id])
    save_version(base, reason="conflict", author="energisa", removed=[reconnection_id])

    assert content(load_active_cases(base)) == content([FINE])

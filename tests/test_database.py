from dataclasses import replace

import psycopg
import pytest

from enovaia.config import get_settings
from enovaia.data import Case, CatalogEntry
from enovaia.database import (
    BlockedLawsuitError,
    Correction,
    MissingLawsuitError,
    NothingToRevertError,
    RulingConflictError,
    UnknownObfError,
    create_schema,
    load_active_cases,
    load_obf_catalog,
    revert_last_version,
    save_blocked_lawsuits,
    save_cases,
    save_catalog,
    save_correction,
    save_version,
)

CATALOG = {
    "208": CatalogEntry("208", "Religar a unidade", "Restabelecer o fornecimento"),
    "209": CatalogEntry("209", "Abster-se de suspender", "Não cortar a energia"),
    "617": CatalogEntry("617", "Pagar multa", "Multa por descumprimento"),
}

RECONNECTION = Case("x1", "111", "Liminar", "Religue a energia.", frozenset({"208", "209"}))
FINE = Case("x2", "222", "Sentença", "Pague a multa diária.", frozenset({"617"}))
CORRECTION = Correction(
    lawsuit="444",
    decision_type="Liminar",
    ruling="Não corte a energia da unidade.",
    obfs=frozenset({"209"}),
    author="Ana",
)
RECONNECTION_RELABELED = replace(CORRECTION, ruling="RELIGUE  a energia.", obfs=frozenset({"208"}))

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


def test_catalog_is_read_back_in_the_order_it_was_saved(connection):
    create_schema(connection)
    catalog = {
        code: CatalogEntry(code, f"Descrição da {code}", f"Orientação da {code}")
        for code in ("703", "208", "29")
    }
    save_catalog(connection, catalog, pairs=(), exclusions=())

    assert list(load_obf_catalog(connection).items()) == list(catalog.items())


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


@pytest.fixture
def seeded(base):
    case_ids = save_cases(base, [RECONNECTION, FINE], source="seed", author="energisa")
    save_version(base, reason="seed", author="energisa", added=case_ids)
    return base


def test_saved_correction_enters_the_active_cases_at_once(seeded):
    before = load_active_cases(seeded)

    saved = save_correction(seeded, CORRECTION)

    assert load_active_cases(seeded) == [*before, saved]
    assert content([saved]) == [("444", "Liminar", CORRECTION.ruling, CORRECTION.obfs)]


def test_correction_records_source_author_and_normalized_lawsuit(seeded):
    formatted = replace(CORRECTION, lawsuit="0000444-55.2025.8.12.0001")

    saved = save_correction(seeded, formatted)

    recorded = seeded.execute(
        "SELECT cases.lawsuit, cases.external_id, cases.source, cases.author,"
        " base_version.reason, base_version.author"
        " FROM cases"
        " JOIN base_change ON base_change.case_id = cases.id"
        " JOIN base_version ON base_version.id = base_change.version_id"
        " WHERE cases.id = %s",
        (int(saved.case_id),),
    ).fetchall()
    assert recorded == [("00004445520258120001", None, "correction", "Ana", "correction", "Ana")]


def saved_rows(connection) -> tuple[int, int]:
    return connection.execute(
        "SELECT (SELECT count(*) FROM cases), (SELECT count(*) FROM base_version)"
    ).fetchone()


def test_correction_without_lawsuit_is_refused_and_saves_nothing(seeded):
    before = saved_rows(seeded)

    with pytest.raises(MissingLawsuitError):
        save_correction(seeded, replace(CORRECTION, lawsuit=" "))

    assert saved_rows(seeded) == before


def test_correction_from_a_blocked_lawsuit_is_refused_and_saves_nothing(seeded):
    save_blocked_lawsuits(seeded, ["00009995520258120001"])
    before = saved_rows(seeded)

    with pytest.raises(BlockedLawsuitError):
        save_correction(seeded, replace(CORRECTION, lawsuit="0000999-55.2025.8.12.0001"))

    assert saved_rows(seeded) == before


def test_correction_with_an_obf_outside_the_catalog_is_refused_and_saves_nothing(seeded):
    before = saved_rows(seeded)

    with pytest.raises(UnknownObfError):
        save_correction(seeded, replace(CORRECTION, obfs=frozenset({"209", "999"})))

    assert saved_rows(seeded) == before


def test_correction_with_the_text_of_an_active_case_and_other_obfs_warns_and_saves_nothing(
    seeded,
):
    existing = load_active_cases(seeded)[0]
    before = saved_rows(seeded)

    with pytest.raises(RulingConflictError) as warning:
        save_correction(seeded, RECONNECTION_RELABELED)

    assert warning.value.cases == [existing]
    assert saved_rows(seeded) == before


def latest_changes(connection) -> list[tuple[int, str]]:
    return connection.execute(
        "SELECT case_id, action FROM base_change"
        " WHERE version_id = (SELECT max(id) FROM base_version)"
        " ORDER BY case_id"
    ).fetchall()


def test_confirmed_conflict_replaces_the_existing_case_in_the_same_version(seeded):
    existing, fine = load_active_cases(seeded)
    existing_id = int(existing.case_id)
    confirmed = replace(RECONNECTION_RELABELED, supersedes_case_id=existing_id)

    saved = save_correction(seeded, confirmed)

    assert load_active_cases(seeded) == [fine, saved]
    assert latest_changes(seeded) == [(existing_id, "remove"), (int(saved.case_id), "add")]
    supersedes = seeded.execute(
        "SELECT supersedes_case_id FROM cases WHERE id = %s", (int(saved.case_id),)
    ).fetchone()
    assert supersedes == (existing_id,)


def test_confirmation_without_a_conflict_is_refused_and_saves_nothing(seeded):
    _, fine = load_active_cases(seeded)
    before = saved_rows(seeded)

    with pytest.raises(RulingConflictError) as warning:
        save_correction(seeded, replace(CORRECTION, supersedes_case_id=int(fine.case_id)))

    assert warning.value.cases == []
    assert saved_rows(seeded) == before


def test_confirmed_conflict_removes_every_active_case_with_the_old_label(seeded):
    existing, fine = load_active_cases(seeded)
    save_correction(seeded, replace(RECONNECTION_RELABELED, obfs=RECONNECTION.obfs))
    confirmed = replace(RECONNECTION_RELABELED, supersedes_case_id=int(existing.case_id))

    saved = save_correction(seeded, confirmed)

    assert load_active_cases(seeded) == [fine, saved]


def test_correction_with_the_text_and_the_obfs_of_an_active_case_is_saved_without_warning(
    seeded,
):
    same_label = replace(RECONNECTION_RELABELED, obfs=RECONNECTION.obfs)

    saved = save_correction(seeded, same_label)

    assert load_active_cases(seeded)[-1] == saved


def test_case_that_left_the_search_does_not_trigger_the_warning(seeded):
    existing, _ = load_active_cases(seeded)
    save_version(seeded, reason="conflict", author="energisa", removed=[int(existing.case_id)])

    saved = save_correction(seeded, RECONNECTION_RELABELED)

    assert load_active_cases(seeded)[-1] == saved


def latest_version(connection) -> tuple[int, str, str, int | None]:
    return connection.execute(
        "SELECT id, reason, author, reverts_version_id FROM base_version"
        " WHERE id = (SELECT max(id) FROM base_version)"
    ).fetchone()


def test_revert_brings_back_the_active_cases_of_the_previous_version(seeded):
    before = load_active_cases(seeded)
    save_correction(seeded, CORRECTION)
    correction_version_id = latest_version(seeded)[0]

    revert_last_version(seeded, author="Bruno")

    assert load_active_cases(seeded) == before
    assert latest_version(seeded)[1:] == ("revert", "Bruno", correction_version_id)


def test_two_reverts_in_a_row_go_back_two_versions(seeded):
    seed_cases = load_active_cases(seeded)
    save_correction(seeded, CORRECTION)
    doubled_fine = replace(CORRECTION, ruling="Pague a multa em dobro.", obfs=frozenset({"617"}))
    save_correction(seeded, doubled_fine)

    revert_last_version(seeded, author="Bruno")
    revert_last_version(seeded, author="Bruno")

    assert load_active_cases(seeded) == seed_cases


def test_reverting_a_confirmed_conflict_brings_the_old_case_back(seeded):
    before = load_active_cases(seeded)
    existing_id = int(before[0].case_id)
    save_correction(seeded, replace(RECONNECTION_RELABELED, supersedes_case_id=existing_id))

    revert_last_version(seeded, author="Bruno")

    assert load_active_cases(seeded) == before


def test_revert_never_undoes_the_initial_load(seeded):
    before = saved_rows(seeded)

    with pytest.raises(NothingToRevertError):
        revert_last_version(seeded, author="Bruno")

    assert saved_rows(seeded) == before

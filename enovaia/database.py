from collections.abc import Collection, Iterable, Mapping, Sequence
from itertools import groupby
from operator import itemgetter
from pathlib import Path

import psycopg

from enovaia.data import Case, CatalogEntry
from enovaia.ruling_hash import ruling_hash

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

INSERT_OBF = "INSERT INTO obf (code, description, guidance) VALUES (%s, %s, %s)"
INSERT_OBF_RELATION = "INSERT INTO obf_relation (code_a, code_b, kind) VALUES (%s, %s, %s)"
INSERT_CASE = """
    INSERT INTO cases (external_id, lawsuit, decision_type, ruling, ruling_hash, source, author)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    RETURNING id
"""
INSERT_CASE_OBF = "INSERT INTO case_obf (case_id, obf_code) VALUES (%s, %s)"
INSERT_VERSION = "INSERT INTO base_version (reason, author) VALUES (%s, %s) RETURNING id"
INSERT_CHANGE = "INSERT INTO base_change (version_id, case_id, action) VALUES (%s, %s, %s)"
INSERT_BLOCKED_LAWSUIT = "INSERT INTO blocked_lawsuit (lawsuit) VALUES (%s)"
SELECT_ACTIVE_CASES = """
    SELECT
        active_cases.id,
        active_cases.lawsuit,
        active_cases.decision_type,
        active_cases.ruling,
        case_obf.obf_code
    FROM active_cases
    LEFT JOIN case_obf ON case_obf.case_id = active_cases.id
    ORDER BY active_cases.id, case_obf.obf_code
"""


def create_schema(connection: psycopg.Connection) -> None:
    connection.execute(SCHEMA_PATH.read_text(encoding="utf-8"))


def _insert_many(connection: psycopg.Connection, query: str, rows: Sequence[tuple]) -> None:
    with connection.cursor() as cursor:
        cursor.executemany(query, rows)


def save_catalog(
    connection: psycopg.Connection,
    catalog: Mapping[str, CatalogEntry],
    pairs: Iterable[tuple[str, str]],
    exclusions: Iterable[tuple[str, str]],
) -> None:
    obfs = [(entry.code, entry.description, entry.guidance) for entry in catalog.values()]
    _insert_many(connection, INSERT_OBF, obfs)
    relations = [(*pair, "pair") for pair in pairs] + [
        (*exclusion, "exclusive") for exclusion in exclusions
    ]
    _insert_many(connection, INSERT_OBF_RELATION, relations)


def _insert_case(connection: psycopg.Connection, case: Case, source: str, author: str) -> int:
    row = connection.execute(
        INSERT_CASE,
        (
            case.case_id,
            case.lawsuit,
            case.decision_type,
            case.ruling,
            ruling_hash(case.ruling),
            source,
            author,
        ),
    ).fetchone()
    return row[0]


def save_cases(
    connection: psycopg.Connection, cases: Sequence[Case], source: str, author: str
) -> list[int]:
    case_ids = [_insert_case(connection, case, source, author) for case in cases]
    case_obfs = [
        (case_id, code)
        for case_id, case in zip(case_ids, cases, strict=True)
        for code in sorted(case.obfs)
    ]
    _insert_many(connection, INSERT_CASE_OBF, case_obfs)
    return case_ids


def save_version(
    connection: psycopg.Connection,
    reason: str,
    author: str,
    added: Collection[int] = (),
    removed: Collection[int] = (),
) -> None:
    version_id = connection.execute(INSERT_VERSION, (reason, author)).fetchone()[0]
    changes = [(version_id, case_id, "add") for case_id in added] + [
        (version_id, case_id, "remove") for case_id in removed
    ]
    _insert_many(connection, INSERT_CHANGE, changes)


def save_blocked_lawsuits(connection: psycopg.Connection, lawsuits: Iterable[str]) -> None:
    _insert_many(connection, INSERT_BLOCKED_LAWSUIT, [(lawsuit,) for lawsuit in lawsuits])


def load_active_cases(connection: psycopg.Connection) -> list[Case]:
    rows = connection.execute(SELECT_ACTIVE_CASES).fetchall()
    return [
        Case(
            case_id=str(case_id),
            lawsuit=lawsuit,
            decision_type=decision_type,
            ruling=ruling,
            obfs=frozenset(row[-1] for row in group if row[-1] is not None),
        )
        for (case_id, lawsuit, decision_type, ruling), group in groupby(
            rows, key=itemgetter(0, 1, 2, 3)
        )
    ]

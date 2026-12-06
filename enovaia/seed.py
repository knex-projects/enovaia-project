from collections.abc import Sequence
from pathlib import Path

import psycopg

from enovaia.config import get_settings
from enovaia.data import Case, load_catalog, load_dev_cases, load_test_lawsuits
from enovaia.database import (
    create_schema,
    load_active_cases,
    save_blocked_lawsuits,
    save_cases,
    save_catalog,
    save_version,
)
from enovaia.indication import PAIRS

SEED_AUTHOR = "energisa"
EXCLUSIONS = (("618", "679"),)
CONFLICT_REMOVED_CASE_IDS = ("10",)


def _conflict_removals(cases: Sequence[Case], case_ids: Sequence[int]) -> list[int]:
    ids_by_spreadsheet_id = {
        case.case_id: case_id for case, case_id in zip(cases, case_ids, strict=True)
    }
    return [ids_by_spreadsheet_id[case_id] for case_id in CONFLICT_REMOVED_CASE_IDS]


def seed(connection: psycopg.Connection, workbook_path: Path, split_path: Path) -> None:
    cases = load_dev_cases(workbook_path, split_path)
    save_catalog(connection, load_catalog(workbook_path), pairs=PAIRS, exclusions=EXCLUSIONS)
    case_ids = save_cases(connection, cases, source="seed", author=SEED_AUTHOR)
    save_version(connection, reason="seed", author=SEED_AUTHOR, added=case_ids)
    removed = _conflict_removals(cases, case_ids)
    save_version(connection, reason="conflict", author=SEED_AUTHOR, removed=removed)
    save_blocked_lawsuits(connection, sorted(load_test_lawsuits(workbook_path, split_path)))


def main() -> None:
    settings = get_settings()
    with psycopg.connect(settings.database_url) as connection:
        create_schema(connection)
        seed(connection, settings.workbook_path, settings.split_path)
        active_cases = load_active_cases(connection)
    print(f"Carga inicial gravada: {len(active_cases)} casos ativos.")


if __name__ == "__main__":
    main()

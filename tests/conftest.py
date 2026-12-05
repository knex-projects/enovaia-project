import json
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

import psycopg
import pytest
from openpyxl import Workbook

from enovaia.config import get_settings

DataFiles = tuple[Path, Path]


@pytest.fixture
def connection() -> Iterator[psycopg.Connection]:
    with psycopg.connect(get_settings().database_url) as connection:
        connection.execute("CREATE SCHEMA isolated_test")
        connection.execute("SET LOCAL search_path TO isolated_test")
        yield connection
        connection.rollback()


@pytest.fixture
def write_data_files(tmp_path: Path) -> Callable[[Sequence, Sequence, dict], DataFiles]:
    def write(catalog_rows: Sequence, labeled_rows: Sequence, split: dict) -> DataFiles:
        workbook = Workbook()
        workbook.active.title = "Solicitações"
        for title, rows in (("OBFs", catalog_rows), ("Amostra com gabarito", labeled_rows)):
            sheet = workbook.create_sheet(title)
            for row in rows:
                sheet.append(row)
        workbook_path = tmp_path / "cases.xlsx"
        workbook.save(workbook_path)
        split_path = tmp_path / "split.json"
        split_path.write_text(json.dumps(split), encoding="utf-8")
        return workbook_path, split_path

    return write

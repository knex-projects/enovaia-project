import json
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from openpyxl import Workbook

DataFiles = tuple[Path, Path]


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

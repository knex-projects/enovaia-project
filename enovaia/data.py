import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

LABELED_SHEET = "Amostra com gabarito"
CATALOG_SHEET = "OBFs"

ID_COLUMN = "id"
LAWSUIT_COLUMN = "processo"
DECISION_TYPE_COLUMN = "tipo"
RULING_COLUMN = "dispos"
LABEL_COLUMN = "indica"
LABELED_COLUMNS = (ID_COLUMN, LAWSUIT_COLUMN, DECISION_TYPE_COLUMN, RULING_COLUMN, LABEL_COLUMN)
LAWSUIT_ONLY_COLUMNS = (ID_COLUMN, LAWSUIT_COLUMN)

CODE_COLUMN = "código"
DESCRIPTION_COLUMN = "descrição"
GUIDANCE_COLUMN = "detalhamento"
CATALOG_COLUMNS = (CODE_COLUMN, DESCRIPTION_COLUMN, GUIDANCE_COLUMN)

INTEGER_ID = re.compile(r"\d+(\.0+)?")
NON_DIGIT = re.compile(r"\D")
OBF_CODE_AT_LINE_START = re.compile(r"^\s*(\d{2,3})(?!\d)", re.MULTILINE)


@dataclass(frozen=True)
class Case:
    case_id: str
    lawsuit: str
    decision_type: str | None
    ruling: str
    obfs: frozenset[str]


@dataclass(frozen=True)
class CatalogEntry:
    code: str
    description: str
    guidance: str


def normalize_case_id(value: object) -> str:
    text = str(value).strip()
    return str(int(float(text))) if INTEGER_ID.fullmatch(text) else text


def normalize_lawsuit(value: object) -> str:
    text = str(value).strip()
    return NON_DIGIT.sub("", text) or text.lower()


def _text(value: object) -> str:
    return str(value or "").strip()


def parse_obf_codes(label: object, catalog_codes: set[str]) -> frozenset[str]:
    found = OBF_CODE_AT_LINE_START.findall(_text(label))
    return frozenset(code for code in found if code in catalog_codes)


def _column_positions(header: tuple, wanted: tuple[str, ...]) -> dict[str, int]:
    positions: dict[str, int] = {}
    for position, title in enumerate(header):
        lowered = str(title or "").strip().lower()
        for name in wanted:
            if name not in positions and lowered.startswith(name):
                positions[name] = position
    missing = [name for name in wanted if name not in positions]
    if missing:
        raise KeyError(f"columns not found: {missing}")
    return positions


def _read_records(workbook_path: Path, sheet: str, wanted: tuple[str, ...]) -> Iterator[dict]:
    workbook = load_workbook(workbook_path, read_only=True)
    try:
        rows = workbook[sheet].iter_rows(values_only=True)
        positions = _column_positions(next(rows), wanted)
        for row in rows:
            if row[positions[wanted[0]]] is None:
                continue
            yield {name: row[positions[name]] for name in wanted}
    finally:
        workbook.close()


def _split_case_ids(split_path: Path, side: str) -> set[str]:
    split = json.loads(Path(split_path).read_text(encoding="utf-8"))
    return set(split[side])


def load_catalog(workbook_path: Path) -> dict[str, CatalogEntry]:
    entries = {}
    for record in _read_records(workbook_path, CATALOG_SHEET, CATALOG_COLUMNS):
        code = normalize_case_id(record[CODE_COLUMN])
        entries[code] = CatalogEntry(
            code=code,
            description=_text(record[DESCRIPTION_COLUMN]),
            guidance=_text(record[GUIDANCE_COLUMN]),
        )
    return entries


def _load_cases(workbook_path: Path, split_path: Path, side: str) -> list[Case]:
    side_ids = _split_case_ids(split_path, side)
    catalog_codes = set(load_catalog(workbook_path))
    cases = []
    for record in _read_records(workbook_path, LABELED_SHEET, LABELED_COLUMNS):
        case_id = normalize_case_id(record[ID_COLUMN])
        if case_id not in side_ids:
            continue
        cases.append(
            Case(
                case_id=case_id,
                lawsuit=normalize_lawsuit(record[LAWSUIT_COLUMN]),
                decision_type=_text(record[DECISION_TYPE_COLUMN]),
                ruling=_text(record[RULING_COLUMN]),
                obfs=parse_obf_codes(record[LABEL_COLUMN], catalog_codes),
            )
        )
    return cases


def load_dev_cases(workbook_path: Path, split_path: Path) -> list[Case]:
    return _load_cases(workbook_path, split_path, "dev")


def load_test_cases(workbook_path: Path, split_path: Path) -> list[Case]:
    return _load_cases(workbook_path, split_path, "test")


def load_test_lawsuits(workbook_path: Path, split_path: Path) -> frozenset[str]:
    test_ids = _split_case_ids(split_path, "test")
    records = _read_records(workbook_path, LABELED_SHEET, LAWSUIT_ONLY_COLUMNS)
    return frozenset(
        normalize_lawsuit(record[LAWSUIT_COLUMN])
        for record in records
        if normalize_case_id(record[ID_COLUMN]) in test_ids
    )

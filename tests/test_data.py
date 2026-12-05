import json

import pytest
from openpyxl import Workbook

from enovaia.data import CatalogEntry, load_catalog, load_dev_cases

CATALOG_ROWS = [
    ("Código", "Descrição", "Detalhamento Simplificado"),
    (208, "Religar a unidade", "Restabelecer o fornecimento"),
    (209, "Abster-se de suspender", "Não suspender o fornecimento"),
    (617, "Pagar multa", "Multa por descumprimento"),
]

LABELED_ROWS = [
    ("ID", "PROCESSO", "TIPO DA DECISÃO", "Dispostivo da decisão", "Indicação de OBF esperada"),
    (1, "0001234-56.2024.8.12.0001", " Liminar ", " Religue-se. ", "208 - Religar\n209 - Abster"),
    (2.0, "0001234-56.2024.8.12.0001", "Liminar", "Religue-se.", "208 - Religar"),
    (3, "0009999-11.2024.8.12.0002", "Sentença", "Pague a multa.", "617 - Multa\n999 - Outra"),
    (4, "0005555-22.2024.8.12.0003", "Sentença", "Julgo procedente.", "617 - Multa"),
    (5, "0007777-33.2024.8.12.0004", "Despacho", "Intime-se. Ver 617.", None),
    (None, None, None, None, None),
]

SPLIT = {"seed": 42, "test_share": 0.3, "dev": ["1", "2", "3", "5"], "test": ["4"]}


@pytest.fixture
def data_files(tmp_path):
    workbook = Workbook()
    workbook.active.title = "Solicitações"
    for title, rows in (("OBFs", CATALOG_ROWS), ("Amostra com gabarito", LABELED_ROWS)):
        sheet = workbook.create_sheet(title)
        for row in rows:
            sheet.append(row)
    workbook_path = tmp_path / "cases.xlsx"
    workbook.save(workbook_path)
    split_path = tmp_path / "split.json"
    split_path.write_text(json.dumps(SPLIT), encoding="utf-8")
    return workbook_path, split_path


def test_load_dev_cases_returns_only_dev_cases(data_files):
    cases = load_dev_cases(*data_files)

    assert [case.case_id for case in cases] == ["1", "2", "3", "5"]


def test_case_fields_are_normalized(data_files):
    first = load_dev_cases(*data_files)[0]

    assert first.lawsuit == "00012345620248120001"
    assert first.decision_type == "Liminar"
    assert first.ruling == "Religue-se."


def test_obf_codes_are_read_from_each_line(data_files):
    cases = {case.case_id: case for case in load_dev_cases(*data_files)}

    assert cases["1"].obfs == {"208", "209"}


def test_obf_codes_outside_catalog_are_dropped(data_files):
    cases = {case.case_id: case for case in load_dev_cases(*data_files)}

    assert cases["3"].obfs == {"617"}


def test_case_without_label_has_no_obfs(data_files):
    cases = {case.case_id: case for case in load_dev_cases(*data_files)}

    assert cases["5"].obfs == frozenset()


def test_load_catalog_reads_code_description_and_guidance(data_files):
    workbook_path, _ = data_files

    catalog = load_catalog(workbook_path)

    assert list(catalog) == ["208", "209", "617"]
    assert catalog["617"] == CatalogEntry("617", "Pagar multa", "Multa por descumprimento")

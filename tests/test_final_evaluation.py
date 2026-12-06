import hashlib
import json
import re
from contextlib import nullcontext
from dataclasses import fields
from pathlib import Path

import psycopg
import pytest

import enovaia
from enovaia.config import get_settings
from enovaia.data import Case, CatalogEntry
from enovaia.database import create_schema, save_cases, save_catalog, save_version
from enovaia.evaluation import Metrics
from enovaia.final_evaluation import main
from enovaia.generation.answer import ModelAnswer, ModelIndication
from enovaia.generation.llm import GenerationError, LlmClient, Usage
from enovaia.generation.prompt import NEW_RULING_HEADER, build_instructions
from enovaia.indication import PAIRS

CATALOG = {
    code: CatalogEntry(code, f"Descrição da {code}", f"Orientação da {code}")
    for code in ("208", "209", "617", "692")
}

RETIRED_RULING = "Religue a energia conforme o texto retirado da busca."

BASE_CASES = [
    Case("1", "101", "Liminar", "Religue a energia da unidade.", frozenset({"208", "692"})),
    Case("2", "102", "Liminar", "Religue a energia hoje.", frozenset({"208", "209"})),
    Case("3", "103", "Liminar", "Religue a energia agora.", frozenset({"208", "692"})),
    Case("4", "104", "Sentença", "Pague a multa diária.", frozenset({"617"})),
    Case("5", "105", "Sentença", "Intime-se a ré da multa.", frozenset({"617"})),
    Case("6", "106", "Liminar", RETIRED_RULING, frozenset({"692"})),
]

DEV_SPREADSHEET_MARK = "Planilha de desenvolvimento"

CATALOG_ROWS = [
    ("Código", "Descrição", "Detalhamento"),
    *((int(entry.code), entry.description, entry.guidance) for entry in CATALOG.values()),
]

LABELED_ROWS = [
    ("ID", "Processo", "Tipo", "Dispositivo", "Indicação"),
    (1, "0000101-00.2024.8.12.0001", "Liminar", f"{DEV_SPREADSHEET_MARK}: religue.", "208"),
    (2, "0000102-00.2024.8.12.0001", "Sentença", f"{DEV_SPREADSHEET_MARK}: multa.", "617"),
    (31, "0000301-00.2024.8.12.0001", "Liminar", "Religue a energia da autora.", "208\n209"),
    (32, "0000302-00.2024.8.12.0001", "Sentença", "Pague a multa fixada.", "617"),
    (33, "0000302-00.2024.8.12.0001", "Sentença", "Pague a multa vencida.", "617"),
]

SPLIT = {"seed": 42, "test_share": 0.3, "dev": ["1", "2"], "test": ["31", "32", "33"]}

TEST_RULINGS = ("Religue a energia da autora.", "Pague a multa fixada.", "Pague a multa vencida.")


class FakeLlm:
    model = "gpt-6-luna"

    def __init__(self, answers: dict[str, list[str]]) -> None:
        self.answers = answers
        self.inputs: list[str] = []

    def generate(self, instructions: str, user_input: str) -> tuple[ModelAnswer, Usage]:
        self.inputs.append(user_input)
        ruling = user_input.split(NEW_RULING_HEADER)[-1]
        for word, codes in self.answers.items():
            if word in ruling:
                return self._answer(codes), Usage("gpt-6-luna-2026-11-01", 1000, 400, 200)
        raise GenerationError("no structured answer (status incomplete)")

    @staticmethod
    def _answer(codes: list[str]) -> ModelAnswer:
        return ModelAnswer(
            orders=["Cumprir a decisão"],
            indications=[
                ModelIndication(code=code, justification="Motivo", confidence=90, excerpt="")
                for code in codes
            ],
            abstained=False,
            abstention_reason=None,
        )


@pytest.fixture
def base(connection):
    create_schema(connection)
    save_catalog(connection, CATALOG, pairs=PAIRS[:1], exclusions=())
    case_ids = save_cases(connection, BASE_CASES, source="seed", author="energisa")
    save_version(connection, reason="seed", author="energisa", added=case_ids)
    save_version(connection, reason="conflict", author="energisa", removed=case_ids[-1:])
    return connection


@pytest.fixture
def llm() -> FakeLlm:
    return FakeLlm({"Religue": ["208"], "Pague": ["617"]})


@pytest.fixture
def command(base, llm, write_data_files, tmp_path, monkeypatch):
    workbook_path, split_path = write_data_files(CATALOG_ROWS, LABELED_ROWS, SPLIT)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKBOOK_PATH", str(workbook_path))
    monkeypatch.setenv("SPLIT_PATH", str(split_path))
    monkeypatch.setattr(LlmClient, "from_settings", lambda settings: llm)
    monkeypatch.setattr("enovaia.final_evaluation.psycopg.connect", lambda url: nullcontext(base))
    get_settings.cache_clear()
    yield base
    get_settings.cache_clear()


def precedents_shown(user_input: str) -> str:
    return user_input.split(NEW_RULING_HEADER)[0]


def add_active_cases(connection, cases: list[Case]) -> list[int]:
    case_ids = save_cases(connection, cases, source="seed", author="energisa")
    save_version(connection, reason="batch", author="energisa", added=case_ids)
    return case_ids


def test_active_case_with_a_test_lawsuit_or_ruling_stops_the_command_before_the_llm(command, llm):
    same_lawsuit, same_ruling, both = add_active_cases(
        command,
        [
            Case("", "00003010020248120001", "Liminar", "Outro texto qualquer.", frozenset()),
            Case("", "999", "Sentença", "  PAGUE a multa   fixada. ", frozenset({"617"})),
            Case("", "00003020020248120001", "Sentença", "Pague a multa vencida.", frozenset()),
        ],
    )

    with pytest.raises(SystemExit) as stopped:
        main(["--workers", "2"])

    message = str(stopped.value)
    assert f"Caso ativo {same_lawsuit}: mesmo processo" in message.splitlines()
    assert f"Caso ativo {same_ruling}: mesmo texto" in message.splitlines()
    assert f"Caso ativo {both}: mesmo processo e mesmo texto" in message.splitlines()
    assert llm.inputs == []
    assert not Path("results").exists()


def test_a_split_without_test_cases_stops_the_command_before_the_llm(
    command, llm, tmp_path, monkeypatch
):
    empty_split = tmp_path / "empty-split.json"
    empty_split.write_text(json.dumps({**SPLIT, "test": []}), encoding="utf-8")
    monkeypatch.setenv("SPLIT_PATH", str(empty_split))
    get_settings.cache_clear()

    with pytest.raises(SystemExit) as stopped:
        main(["--workers", "2"])

    assert "nenhum caso de teste" in str(stopped.value)
    assert llm.inputs == []
    assert not Path("results").exists()


USES_PATH = Path("results") / "final-evaluation-uses.jsonl"


def recorded_uses() -> list[dict]:
    return [json.loads(line) for line in USES_PATH.read_text(encoding="utf-8").splitlines()]


def test_each_measurement_appends_one_use_and_the_summary_counts_the_uses(command, capsys):
    main(["--workers", "2"])
    first_summary = capsys.readouterr().out
    main(["--workers", "2"])
    second_summary = capsys.readouterr().out

    assert len(recorded_uses()) == 2
    assert "Uso 1 do conjunto de teste" in first_summary
    assert "Uso 2 do conjunto de teste" in second_summary
    assert f"Registro: {USES_PATH}" in second_summary


def test_use_records_the_d10_metrics_before_and_after_the_check(command):
    main(["--workers", "2"])

    [use] = recorded_uses()
    model, final = use["metrics"]["model_answer"], use["metrics"]["final_answer"]
    assert model["cases"] == final["cases"] == 3
    assert model["coverage"] == pytest.approx(3 / 4)
    assert final["coverage"] == pytest.approx(1.0)
    assert final["f2_pairs"] == pytest.approx(1.0)
    assert final["less_frequent_found"] == final["less_frequent_gold"] == 2


def test_use_records_model_prompt_base_version_cases_failures_tokens_and_cost(command, llm):
    llm.answers = {"Religue": ["208"], "fixada": ["617"]}

    main(["--workers", "2"])

    [use] = recorded_uses()
    assert use["model"] == "gpt-6-luna"
    assert use["prompt_hash"] == hashlib.sha256(build_instructions(CATALOG).encode()).hexdigest()
    assert use["base_version_id"] == 2
    assert use["cases"] == 3
    assert use["failures"] == 1
    assert use["tokens"] == {"input_tokens": 2000, "cached_input_tokens": 800, "output_tokens": 400}
    assert use["cost_dollars"] == pytest.approx((1200 * 0.10 + 800 * 0.01 + 400 * 0.50) / 1e6)


def test_use_records_the_f2_pairs_interval_with_its_seed_and_the_same_seed_repeats_it(command, llm):
    llm.answers = {"Religue": ["208"], "fixada": ["617"]}

    main(["--workers", "2"])
    main(["--workers", "2"])

    first, second = recorded_uses()
    assert first["seed"] == second["seed"]
    assert first["resamples"] == second["resamples"] >= 1000
    assert first["f2_pairs_interval_95"] == second["f2_pairs_interval_95"]
    for column in ("model_answer", "final_answer"):
        low, high = first["f2_pairs_interval_95"][column]
        assert low < first["metrics"][column]["f2_pairs"] <= high


def test_summary_shows_the_d10_table_the_interval_the_solution_and_the_cost(command, llm, capsys):
    llm.answers = {"Religue": ["208"], "fixada": ["617"]}

    main(["--workers", "2"])

    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("Avaliação final de ")
    assert "Casos: 3 | falhas: 1 | abstenções: 0" in lines
    assert ["Cobertura", "50,0%", "75,0%"] in [line.split() for line in lines]
    assert "Intervalo de 95% do F2 por pares: Modelo 55,6 a 100,0 | Final 55,6 a 100,0" in lines
    assert any(line.startswith("Base: versão 2 | prompt ") for line in lines)
    assert any(line.startswith("Custo: US$ ") for line in lines)


TABLES = (
    "obf",
    "obf_relation",
    "base_version",
    "suggestion",
    "cases",
    "case_obf",
    "base_change",
    "blocked_lawsuit",
    "suggestion_precedent",
    "suggestion_obf",
)


def row_counts(connection) -> dict[str, int]:
    return {
        table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in TABLES
    }


def test_the_command_writes_nothing_and_its_transaction_refuses_writes(command):
    before = row_counts(command)

    main(["--workers", "2"])

    assert row_counts(command) == before
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        command.execute("INSERT INTO blocked_lawsuit (lawsuit) VALUES ('1')")


def test_each_test_case_gets_five_precedents_from_the_active_base_and_none_from_the_spreadsheet(
    command, llm
):
    main(["--workers", "2"])

    assert sorted(text.split(NEW_RULING_HEADER)[1].strip() for text in llm.inputs) == sorted(
        TEST_RULINGS
    )
    assert all(len(re.findall(r"^Precedente \d", text, re.MULTILINE)) == 5 for text in llm.inputs)
    shown = "".join(precedents_shown(text) for text in llm.inputs)
    assert DEV_SPREADSHEET_MARK not in shown
    assert RETIRED_RULING not in shown


RECORD_KEYS = {
    "date",
    "model",
    "prompt_hash",
    "base_version_id",
    "cases",
    "failures",
    "metrics",
    "seed",
    "resamples",
    "f2_pairs_interval_95",
    "tokens",
    "cost_dollars",
}
TEST_CASE_IDS = {"31", "32", "33"}
TEST_LAWSUITS = ("0000301", "0000302", "00003010020248120001", "00003020020248120001")


def texts_in(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in texts_in(item)]
    if isinstance(value, list):
        return [text for item in value for text in texts_in(item)]
    return []


def test_summary_and_record_carry_no_case_id_text_gold_or_answer(command, llm, capsys):
    llm.answers = {"Religue": ["208"], "fixada": ["617"]}

    main(["--workers", "2"])

    summary = capsys.readouterr().out
    [use] = recorded_uses()
    assert set(use) == RECORD_KEYS
    metric_names = {field.name for field in fields(Metrics)}
    assert all(set(use["metrics"][column]) == metric_names for column in use["metrics"])
    assert sorted(texts_in(use)) == sorted([use["date"], use["model"], use["prompt_hash"]])
    assert not TEST_CASE_IDS & set(re.findall(r"[\w,]+", summary.replace(use["date"], "")))
    assert not any(ruling in summary for ruling in TEST_RULINGS)
    assert not any(lawsuit in summary for lawsuit in TEST_LAWSUITS)


def test_the_base_size_and_seed_of_the_dev_measurement_are_refused(command, llm):
    for option in (["--base-size", "5"], ["--seed", "7"]):
        with pytest.raises(SystemExit):
            main(option)

    assert llm.inputs == []
    assert not USES_PATH.exists()


def test_only_the_final_evaluation_reads_the_test_cases():
    package = Path(enovaia.__file__).parent

    readers = {
        path.relative_to(package).as_posix()
        for path in package.rglob("*.py")
        if "load_test_cases" in path.read_text(encoding="utf-8")
    }

    assert readers == {"data.py", "final_evaluation.py"}

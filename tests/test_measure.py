import json
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from openpyxl import Workbook

from enovaia.config import get_settings
from enovaia.data import Case, CatalogEntry
from enovaia.generation.answer import ModelAnswer, ModelIndication
from enovaia.generation.llm import GenerationError, LlmClient, Usage
from enovaia.generation.prompt import NEW_RULING_HEADER
from enovaia.measure import build_report, main, measure, sample_base, write_report
from enovaia.search.precedents import PrecedentSearch

CATALOG = {
    code: CatalogEntry(code, f"Descrição da {code}", f"Orientação da {code}")
    for code in ("208", "209", "692", "700")
}

MEASURED_AT = datetime(2026, 12, 5, 22, 30, tzinfo=UTC)


def make_case(case_id: str, ruling: str, obfs: set[str], lawsuit: str | None = None) -> Case:
    return Case(
        case_id=case_id,
        lawsuit=lawsuit or f"10{case_id}",
        decision_type="Liminar",
        ruling=ruling,
        obfs=frozenset(obfs),
    )


CASES = [
    make_case("1", "Religue a energia da autora.", {"208", "209"}),
    make_case("2", "Exclua o nome dos cadastros.", {"700"}),
]


SNAPSHOT = "gpt-6-luna-2026-11-01"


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
                return self._answer(codes), Usage(SNAPSHOT, 1000, 400, 200)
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


def run(llm: FakeLlm, cases: list[Case] = CASES, workers: int = 2) -> dict:
    outcomes = measure(cases, PrecedentSearch(cases, CATALOG), CATALOG, llm, workers)
    return build_report(outcomes, llm.model, MEASURED_AT)


def test_final_answer_completes_pairs_and_the_model_answer_keeps_only_what_the_model_said() -> None:
    report = run(FakeLlm({"Religue": ["208"], "Exclua": ["700"]}))

    assert report["metrics"]["model_answer"]["coverage"] == pytest.approx(2 / 3)
    assert report["metrics"]["final_answer"]["coverage"] == pytest.approx(1.0)


def test_a_failed_call_is_recorded_and_scores_as_nothing_predicted_without_stopping_the_rest() -> (
    None
):
    report = run(FakeLlm({"Exclua": ["700"]}))

    assert report["failures"] == [
        {"case_id": "1", "error": "GenerationError: no structured answer (status incomplete)"}
    ]
    assert report["metrics"]["final_answer"]["coverage"] == pytest.approx(1 / 3)


def test_report_carries_date_model_tokens_and_cost_priced_by_the_configured_model() -> None:
    report = run(FakeLlm({"Religue": ["208"], "Exclua": ["700"]}))

    assert report["date"] == "2026-12-05T22:30:00+00:00"
    assert report["model"] == "gpt-6-luna"
    assert report["tokens"] == {
        "input_tokens": 2000,
        "cached_input_tokens": 800,
        "output_tokens": 400,
    }
    assert report["cost_dollars"] == pytest.approx((1200 * 0.10 + 800 * 0.01 + 400 * 0.50) / 1e6)


def test_report_lists_each_case_with_gold_model_answer_final_answer_and_abstention() -> None:
    report = run(FakeLlm({"Religue": ["208"], "Exclua": ["700"]}))

    assert report["cases"] == [
        {
            "case_id": "1",
            "gold": ["208", "209"],
            "model_answer": ["208"],
            "final_answer": ["208", "209"],
            "abstained": False,
        },
        {
            "case_id": "2",
            "gold": ["700"],
            "model_answer": ["700"],
            "final_answer": ["700"],
            "abstained": False,
        },
    ]


def precedents_shown(user_input: str) -> str:
    return user_input.split(NEW_RULING_HEADER)[0]


def test_precedents_never_come_from_the_lawsuit_of_the_measured_case() -> None:
    cases = [
        make_case("1", "Religue a energia da autora.", {"208"}, lawsuit="777"),
        make_case("2", "Exclua o nome dos cadastros.", {"700"}),
        make_case("3", "Religue a energia da autora hoje.", {"208"}, lawsuit="777"),
    ]
    llm = FakeLlm({"Religue": ["208"], "Exclua": ["700"]})

    run(llm, cases)

    relinking = [text for text in llm.inputs if "Religue" in text.split(NEW_RULING_HEADER)[1]]
    assert len(relinking) == 2
    assert all("Religue" not in precedents_shown(text) for text in relinking)


class SimultaneousLlm(FakeLlm):
    def __init__(self, answers: dict[str, list[str]], simultaneous_calls: int) -> None:
        super().__init__(answers)
        self.barrier = threading.Barrier(simultaneous_calls, timeout=5)

    def generate(self, instructions: str, user_input: str) -> tuple[ModelAnswer, Usage]:
        self.barrier.wait()
        return super().generate(instructions, user_input)


def test_calls_run_at_the_same_time_up_to_the_number_of_workers() -> None:
    llm = SimultaneousLlm({"Religue": ["208"], "Exclua": ["700"]}, simultaneous_calls=2)

    report = run(llm, workers=2)

    assert report["failures"] == []


TEST_CASE_MARK = "Restitua em dobro"


def write_data_files(directory: Path) -> tuple[Path, Path]:
    workbook = Workbook()
    catalog_sheet = workbook.active
    catalog_sheet.title = "OBFs"
    catalog_sheet.append(("Código", "Descrição", "Detalhamento"))
    for entry in CATALOG.values():
        catalog_sheet.append((int(entry.code), entry.description, entry.guidance))
    cases_sheet = workbook.create_sheet("Amostra com gabarito")
    cases_sheet.append(("ID", "Processo", "Tipo", "Dispositivo", "Indicação"))
    cases_sheet.append((1, "101", "Liminar", "Religue a energia da autora.", "208\n209"))
    cases_sheet.append((2, "102", "Sentença", "Exclua o nome dos cadastros.", "700"))
    cases_sheet.append((3, "103", "Sentença", f"{TEST_CASE_MARK} o valor cobrado.", "692"))
    workbook_path = directory / "cases.xlsx"
    workbook.save(workbook_path)
    split_path = directory / "split.json"
    split_path.write_text(json.dumps({"dev": ["1", "2"], "test": ["3"]}), encoding="utf-8")
    return workbook_path, split_path


@pytest.fixture
def command_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeLlm]:
    workbook_path, split_path = write_data_files(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:secret@localhost:5432/db")
    monkeypatch.setenv("WORKBOOK_PATH", str(workbook_path))
    monkeypatch.setenv("SPLIT_PATH", str(split_path))
    llm = FakeLlm({"Religue": ["208"], "Exclua": ["700"], TEST_CASE_MARK: ["692"]})
    monkeypatch.setattr(LlmClient, "from_settings", lambda settings: llm)
    get_settings.cache_clear()
    yield llm
    get_settings.cache_clear()


def test_command_measures_only_dev_cases_and_saves_the_report_in_results(
    command_environment: FakeLlm,
) -> None:
    main(["--workers", "2"])

    [report_path] = Path("results").glob("*.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert [row["case_id"] for row in report["cases"]] == ["1", "2"]
    assert len(command_environment.inputs) == 2
    assert not any(TEST_CASE_MARK in text for text in command_environment.inputs)


def test_command_prints_both_answers_side_by_side_with_cost_and_report_path(
    command_environment: FakeLlm, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["--workers", "2"])

    lines = capsys.readouterr().out.splitlines()
    assert "Casos: 2 | falhas: 0 | abstenções: 0" in lines
    assert ["Cobertura", "66,7%", "100,0%"] in [line.split() for line in lines]
    assert ["Menos", "frequentes", "1", "de", "1", "1", "de", "1"] in [
        line.split() for line in lines
    ]
    assert any(line.startswith("Custo: US$ 0,0003") for line in lines)
    assert any(line.startswith("Relatório: results") for line in lines)


class AbstainingLlm(FakeLlm):
    def generate(self, instructions: str, user_input: str) -> tuple[ModelAnswer, Usage]:
        answer, usage = super().generate(instructions, user_input)
        abstention = {"abstained": True, "abstention_reason": "Não é um dispositivo"}
        return answer.model_copy(update=abstention), usage


def test_model_answer_is_read_before_the_check_keeping_catalog_codes_even_when_it_abstains() -> (
    None
):
    report = run(AbstainingLlm({"Religue": ["208", "999", "208"], "Exclua": ["700"]}))

    assert [row["model_answer"] for row in report["cases"]] == [["208"], ["700"]]
    assert [row["final_answer"] for row in report["cases"]] == [[], []]


def test_report_is_saved_directly_in_the_folder_whatever_the_model_name(tmp_path: Path) -> None:
    llm = FakeLlm({"Religue": ["208"], "Exclua": ["700"]})
    llm.model = "azure/gpt-6-luna:latest"

    report_path = write_report(run(llm), tmp_path, MEASURED_AT)

    assert report_path.parent == tmp_path
    assert json.loads(report_path.read_text(encoding="utf-8"))["model"] == llm.model


def test_workers_must_be_a_positive_number(command_environment: FakeLlm) -> None:
    with pytest.raises(SystemExit):
        main(["--workers", "0"])

    assert command_environment.inputs == []


MANY_CASES = [make_case(str(number), f"Dispositivo {number}.", {"692"}) for number in range(1, 21)]


def test_the_same_seed_draws_the_same_base_of_the_requested_size_from_the_cases() -> None:
    base = sample_base(MANY_CASES, 5, seed=3)

    assert len(base) == 5
    assert set(base) <= set(MANY_CASES)
    assert sample_base(MANY_CASES, 5, seed=3) == base
    assert sample_base(MANY_CASES, 5, seed=4) != base


def test_a_size_equal_to_or_above_the_total_keeps_every_case_in_order() -> None:
    assert sample_base(MANY_CASES, 20, seed=3) == MANY_CASES
    assert sample_base(MANY_CASES, 50, seed=3) == MANY_CASES


def test_command_with_a_base_size_searches_only_the_drawn_cases_and_measures_every_dev_case(
    command_environment: FakeLlm,
) -> None:
    main(["--workers", "2", "--base-size", "1", "--seed", "7"])

    [report_path] = Path("results").glob("*.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert [row["case_id"] for row in report["cases"]] == ["1", "2"]
    assert report["base"] == {"size": 1, "dev_cases": 2, "seed": 7}
    precedent_parts = [text.split(NEW_RULING_HEADER)[0] for text in command_environment.inputs]
    rulings = ["Religue a energia da autora.", "Exclua o nome dos cadastros."]
    assert sum(any(ruling in part for part in precedent_parts) for ruling in rulings) == 1


def test_command_without_a_base_size_searches_every_dev_case_as_before(
    command_environment: FakeLlm,
) -> None:
    main(["--workers", "2", "--seed", "7"])

    [report_path] = Path("results").glob("*.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["base"] == {"size": 2, "dev_cases": 2, "seed": None}
    precedent_parts = [text.split(NEW_RULING_HEADER)[0] for text in command_environment.inputs]
    rulings = ["Religue a energia da autora.", "Exclua o nome dos cadastros."]
    assert all(any(ruling in part for part in precedent_parts) for ruling in rulings)


def test_summary_says_which_base_the_search_used(
    command_environment: FakeLlm, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["--workers", "2", "--base-size", "1", "--seed", "7"])
    main(["--workers", "2"])

    lines = capsys.readouterr().out.splitlines()
    assert "Base: sorteio de 1 dos 2 casos de desenvolvimento, semente 7" in lines
    assert "Base: os 2 casos de desenvolvimento" in lines

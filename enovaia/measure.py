import argparse
import json
import random
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from operator import attrgetter
from pathlib import Path

from openai import OpenAIError

from enovaia.config import get_settings
from enovaia.data import Case, CatalogEntry, load_catalog, load_dev_cases
from enovaia.evaluation import CaseResult, summarize
from enovaia.generation.answer import ModelAnswer
from enovaia.generation.llm import GenerationError, LlmClient, Usage, cost_in_dollars
from enovaia.generation.prompt import build_instructions, build_user_input
from enovaia.indication import CheckedAnswer, check_answer
from enovaia.search.precedents import PrecedentSearch

PROG = "python -m enovaia.measure"
RESULTS_DIR = Path("results")
DEFAULT_WORKERS = 8
LABEL_WIDTH = 20
COLUMN_WIDTH = 10
MISSING = "-"


@dataclass(frozen=True)
class CaseOutcome:
    case: Case
    model_answer: frozenset[str] = frozenset()
    checked: CheckedAnswer | None = None
    usage: Usage | None = None
    error: str | None = None

    @property
    def final_answer(self) -> frozenset[str]:
        if self.checked is None:
            return frozenset()
        return frozenset(indication.code for indication in self.checked.indications)

    @property
    def abstained(self) -> bool:
        return self.checked is not None and self.checked.abstained


ANSWER_COLUMNS: dict[str, Callable[[CaseOutcome], frozenset[str]]] = {
    "model_answer": attrgetter("model_answer"),
    "final_answer": attrgetter("final_answer"),
}


def _catalog_codes(answer: ModelAnswer, catalog: Mapping[str, CatalogEntry]) -> frozenset[str]:
    return frozenset(item.code.strip() for item in answer.indications) & catalog.keys()


def measure(
    cases: Sequence[Case],
    search: PrecedentSearch,
    catalog: Mapping[str, CatalogEntry],
    llm: LlmClient,
    workers: int,
) -> list[CaseOutcome]:
    instructions = build_instructions(catalog)

    def indicate(case: Case) -> CaseOutcome:
        precedents = search.select_precedents(case.ruling, case.lawsuit)
        try:
            answer, usage = llm.generate(
                instructions, build_user_input(case.ruling, precedents, catalog)
            )
        except (GenerationError, OpenAIError) as error:
            return CaseOutcome(case, error=f"{type(error).__name__}: {error}")
        return CaseOutcome(
            case,
            model_answer=_catalog_codes(answer, catalog),
            checked=check_answer(answer, case.ruling, precedents, catalog),
            usage=usage,
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(indicate, cases))


def sample_base(cases: Sequence[Case], size: int, seed: int) -> list[Case]:
    if size >= len(cases):
        return list(cases)
    positions = sorted(random.Random(seed).sample(range(len(cases)), size))
    return [cases[position] for position in positions]


def case_results(
    outcomes: Sequence[CaseOutcome], answer_of: Callable[[CaseOutcome], frozenset[str]]
) -> list[CaseResult]:
    return [
        CaseResult(
            case_id=outcome.case.case_id,
            gold=outcome.case.obfs,
            predicted=answer_of(outcome),
            abstained=outcome.abstained,
        )
        for outcome in outcomes
    ]


def build_metrics(outcomes: Sequence[CaseOutcome]) -> dict:
    return {
        column: asdict(summarize(case_results(outcomes, answer_of)))
        for column, answer_of in ANSWER_COLUMNS.items()
    }


def _case_row(outcome: CaseOutcome) -> dict:
    return {
        "case_id": outcome.case.case_id,
        "gold": sorted(outcome.case.obfs),
        "model_answer": sorted(outcome.model_answer),
        "final_answer": sorted(outcome.final_answer),
        "abstained": outcome.abstained,
    }


def _total_usage(outcomes: Sequence[CaseOutcome], model: str) -> Usage:
    usages = [outcome.usage for outcome in outcomes if outcome.usage is not None]
    return Usage(
        model=model,
        input_tokens=sum(usage.input_tokens for usage in usages),
        cached_input_tokens=sum(usage.cached_input_tokens for usage in usages),
        output_tokens=sum(usage.output_tokens for usage in usages),
    )


def build_usage(outcomes: Sequence[CaseOutcome], model: str) -> dict:
    usage = _total_usage(outcomes, model)
    return {
        "tokens": {
            "input_tokens": usage.input_tokens,
            "cached_input_tokens": usage.cached_input_tokens,
            "output_tokens": usage.output_tokens,
        },
        "cost_dollars": cost_in_dollars(usage),
    }


def build_report(outcomes: Sequence[CaseOutcome], model: str, measured_at: datetime) -> dict:
    return {
        "date": measured_at.isoformat(timespec="seconds"),
        "model": model,
        "cases": [_case_row(outcome) for outcome in outcomes],
        "metrics": build_metrics(outcomes),
        "failures": [
            {"case_id": outcome.case.case_id, "error": outcome.error}
            for outcome in outcomes
            if outcome.error is not None
        ],
        **build_usage(outcomes, model),
    }


def write_report(report: dict, directory: Path, measured_at: datetime) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"measurement-{measured_at:%Y%m%dT%H%M%SZ}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _number(value: float | None, digits: int, scale: int = 1) -> str:
    return MISSING if value is None else f"{value * scale:.{digits}f}".replace(".", ",")


def points(value: float | None) -> str:
    return _number(value, 1, scale=100)


def _percent(value: float | None) -> str:
    return MISSING if value is None else f"{points(value)}%"


def _per_case(value: float | None) -> str:
    return _number(value, 2)


METRIC_ROWS: tuple[tuple[str, str, Callable[[float | None], str]], ...] = (
    ("F2 por pares", "f2_pairs", points),
    ("F2", "f2", points),
    ("Cobertura", "coverage", _percent),
    ("Precisão", "precision", _percent),
    ("Acerto exato", "exact_rate", _percent),
    ("Correções por caso", "corrections_per_case", _per_case),
)


def _row(label: str, model_value: str, final_value: str) -> str:
    return f"{label:<{LABEL_WIDTH}}{model_value:>{COLUMN_WIDTH}}{final_value:>{COLUMN_WIDTH}}"


def _less_frequent_found(metrics: dict) -> str:
    return f"{metrics['less_frequent_found']} de {metrics['less_frequent_gold']}"


def metrics_lines(metrics: dict, failures: int) -> list[str]:
    model, final = metrics["model_answer"], metrics["final_answer"]
    return [
        f"Casos: {model['cases']} | falhas: {failures} | abstenções: {model['abstained']}",
        "",
        _row("", "Modelo", "Final"),
        *(_row(label, show(model[key]), show(final[key])) for label, key, show in METRIC_ROWS),
        _row("Menos frequentes", _less_frequent_found(model), _less_frequent_found(final)),
    ]


def usage_lines(report: dict) -> list[str]:
    tokens = report["tokens"]
    cost = report["cost_dollars"]
    return [
        f"Tokens: {tokens['input_tokens']} de entrada ({tokens['cached_input_tokens']} em cache), "
        f"{tokens['output_tokens']} de saída",
        f"Custo: US$ {_number(cost, 4)}" if cost is not None else "Custo: sem preço para o modelo",
    ]


def _base_line(base: dict) -> str:
    if base["seed"] is None:
        return f"Base: os {base['dev_cases']} casos de desenvolvimento"
    return (
        f"Base: sorteio de {base['size']} dos {base['dev_cases']} casos de desenvolvimento, "
        f"semente {base['seed']}"
    )


def format_summary(report: dict, report_path: Path) -> str:
    lines = [
        f"Medição de {report['date']} com {report['model']}",
        *metrics_lines(report["metrics"], len(report["failures"])),
        "",
        _base_line(report["base"]),
        *usage_lines(report),
        f"Relatório: {report_path}",
    ]
    return "\n".join(lines)


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("--workers", type=_positive_int, default=DEFAULT_WORKERS)
    return parser


def parse_arguments(argv: Sequence[str] | None, prog: str) -> argparse.Namespace:
    return _parser(prog).parse_args(argv)


def _parse_measure_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = _parser(PROG)
    parser.add_argument("--base-size", type=_positive_int)
    parser.add_argument("--seed", type=int, default=0)
    return parser.parse_args(argv)


def _base_record(base: Sequence[Case], cases: Sequence[Case], seed: int) -> dict:
    sampled = len(base) < len(cases)
    return {"size": len(base), "dev_cases": len(cases), "seed": seed if sampled else None}


def main(argv: Sequence[str] | None = None) -> None:
    arguments = _parse_measure_arguments(argv)
    settings = get_settings()
    cases = load_dev_cases(settings.workbook_path, settings.split_path)
    catalog = load_catalog(settings.workbook_path)
    base = sample_base(cases, arguments.base_size or len(cases), arguments.seed)
    llm = LlmClient.from_settings(settings)
    measured_at = datetime.now(UTC)
    outcomes = measure(cases, PrecedentSearch(base, catalog), catalog, llm, arguments.workers)
    report = build_report(outcomes, llm.model, measured_at) | {
        "base": _base_record(base, cases, arguments.seed)
    }
    report_path = write_report(report, RESULTS_DIR, measured_at)
    print(format_summary(report, report_path))


if __name__ == "__main__":
    main()

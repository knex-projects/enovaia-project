import json
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from enovaia.config import get_settings
from enovaia.data import Case, load_test_cases
from enovaia.database import ActiveCaseMatch, find_active_case_matches
from enovaia.evaluation import f2_pairs_interval
from enovaia.generation.llm import LlmClient
from enovaia.measure import (
    ANSWER_COLUMNS,
    RESULTS_DIR,
    CaseOutcome,
    build_metrics,
    build_usage,
    case_results,
    measure,
    parse_arguments,
)
from enovaia.ruling_hash import ruling_hash
from enovaia.suggestions import ActiveBase

PROG = "python -m enovaia.final_evaluation"
USES_FILE = "final-evaluation-uses.jsonl"
SEED = 7
RESAMPLES = 2000
STOPPED = (
    "Avaliação final parada: a base ativa tem casos com o processo ou o texto de um caso de "
    "teste. Nada foi medido nem registrado."
)


def _reasons(match: ActiveCaseMatch) -> str:
    reasons = (("mesmo processo", match.same_lawsuit), ("mesmo texto", match.same_ruling))
    return " e ".join(reason for reason, found in reasons if found)


def _refuse_test_cases_in_base(connection: psycopg.Connection, test_cases: Sequence[Case]) -> None:
    matches = find_active_case_matches(
        connection,
        lawsuits={case.lawsuit for case in test_cases},
        ruling_hashes={ruling_hash(case.ruling) for case in test_cases},
    )
    if matches:
        lines = [f"Caso ativo {match.case_id}: {_reasons(match)}" for match in matches]
        raise SystemExit("\n".join([STOPPED, *lines]))


def _by_lawsuit(outcomes: Sequence[CaseOutcome]) -> list[list[CaseOutcome]]:
    lawsuits: dict[str, list[CaseOutcome]] = defaultdict(list)
    for outcome in outcomes:
        lawsuits[outcome.case.lawsuit].append(outcome)
    return [lawsuits[lawsuit] for lawsuit in sorted(lawsuits)]


def _f2_pairs_intervals(outcomes: Sequence[CaseOutcome]) -> dict:
    lawsuits = _by_lawsuit(outcomes)
    return {
        column: f2_pairs_interval(
            [case_results(lawsuit, answer_of) for lawsuit in lawsuits], RESAMPLES, SEED
        )
        for column, answer_of in ANSWER_COLUMNS.items()
    }


def append_use(record: dict, path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as uses:
        uses.write(json.dumps(record, ensure_ascii=False) + "\n")
    return len(path.read_text(encoding="utf-8").splitlines())


def main(argv: Sequence[str] | None = None) -> None:
    arguments = parse_arguments(argv, PROG)
    settings = get_settings()
    test_cases = load_test_cases(settings.workbook_path, settings.split_path)
    llm = LlmClient.from_settings(settings)
    evaluated_at = datetime.now(UTC)
    with psycopg.connect(settings.database_url) as connection:
        _refuse_test_cases_in_base(connection, test_cases)
        base = ActiveBase().snapshot(connection)
    outcomes = measure(test_cases, base.search, base.catalog, llm, arguments.workers)
    record = {
        "date": evaluated_at.isoformat(timespec="seconds"),
        "model": llm.model,
        "prompt_hash": base.prompt_hash,
        "base_version_id": base.version_id,
        "cases": len(outcomes),
        "failures": sum(outcome.error is not None for outcome in outcomes),
        "metrics": build_metrics(outcomes),
        "seed": SEED,
        "resamples": RESAMPLES,
        "f2_pairs_interval_95": _f2_pairs_intervals(outcomes),
        **build_usage(outcomes, llm.model),
    }
    uses_path = RESULTS_DIR / USES_FILE
    uses = append_use(record, uses_path)
    print(f"Uso {uses} do conjunto de teste. Registro: {uses_path}")


if __name__ == "__main__":
    main()

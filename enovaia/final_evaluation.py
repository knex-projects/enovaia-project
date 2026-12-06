import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from enovaia.config import get_settings
from enovaia.data import Case, load_test_cases
from enovaia.database import ActiveCaseMatch, find_active_case_matches
from enovaia.generation.llm import LlmClient
from enovaia.measure import RESULTS_DIR, build_metrics, measure, parse_arguments
from enovaia.ruling_hash import ruling_hash
from enovaia.suggestions import ActiveBase

PROG = "python -m enovaia.final_evaluation"
USES_FILE = "final-evaluation-uses.jsonl"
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
        "metrics": build_metrics(outcomes),
    }
    uses_path = RESULTS_DIR / USES_FILE
    uses = append_use(record, uses_path)
    print(f"Uso {uses} do conjunto de teste. Registro: {uses_path}")


if __name__ == "__main__":
    main()

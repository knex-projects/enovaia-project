from collections.abc import Sequence

import psycopg

from enovaia.config import get_settings
from enovaia.data import Case, load_test_cases
from enovaia.database import ActiveCaseMatch, find_active_case_matches
from enovaia.generation.llm import LlmClient
from enovaia.measure import measure, parse_arguments
from enovaia.ruling_hash import ruling_hash
from enovaia.suggestions import ActiveBase

PROG = "python -m enovaia.final_evaluation"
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


def main(argv: Sequence[str] | None = None) -> None:
    arguments = parse_arguments(argv, PROG)
    settings = get_settings()
    test_cases = load_test_cases(settings.workbook_path, settings.split_path)
    llm = LlmClient.from_settings(settings)
    with psycopg.connect(settings.database_url) as connection:
        _refuse_test_cases_in_base(connection, test_cases)
        base = ActiveBase().snapshot(connection)
    measure(test_cases, base.search, base.catalog, llm, arguments.workers)


if __name__ == "__main__":
    main()

from collections.abc import Sequence

import psycopg

from enovaia.config import get_settings
from enovaia.data import load_test_cases
from enovaia.generation.llm import LlmClient
from enovaia.measure import measure, parse_arguments
from enovaia.suggestions import ActiveBase

PROG = "python -m enovaia.final_evaluation"


def main(argv: Sequence[str] | None = None) -> None:
    arguments = parse_arguments(argv, PROG)
    settings = get_settings()
    test_cases = load_test_cases(settings.workbook_path, settings.split_path)
    llm = LlmClient.from_settings(settings)
    with psycopg.connect(settings.database_url) as connection:
        base = ActiveBase().snapshot(connection)
    measure(test_cases, base.search, base.catalog, llm, arguments.workers)


if __name__ == "__main__":
    main()

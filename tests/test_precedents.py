from enovaia.data import Case, CatalogEntry
from enovaia.search.precedents import PrecedentSearch, Slot

CATALOG = {
    "208": CatalogEntry("208", "Religar a unidade consumidora", "Restabelecer o fornecimento"),
    "209": CatalogEntry("209", "Abster-se de suspender o fornecimento", "Não cortar a energia"),
    "617": CatalogEntry("617", "Pagar multa diária", "Multa por descumprimento"),
    "700": CatalogEntry("700", "Excluir o nome dos cadastros", "Retirar a negativação"),
}

QUERY = "Religue a energia, sob pena de multa diária"
QUERY_LAWSUIT = "999"


def make_case(case_id: str, ruling: str, obfs: set[str], lawsuit: str | None = None) -> Case:
    return Case(
        case_id=case_id,
        lawsuit=lawsuit or f"1{case_id}",
        decision_type="Liminar",
        ruling=ruling,
        obfs=frozenset(obfs),
    )


SIMILAR_CASES = [
    make_case("1", "religue a energia", {"208"}),
    make_case("2", "religue a energia hoje", {"208"}),
    make_case("3", "religue a energia agora", {"208"}),
    make_case("4", "religue a energia logo", {"208"}),
    make_case("5", "religue a energia cedo", {"208"}),
]


def selected_ids(
    cases: list[Case],
    ruling: str = QUERY,
    lawsuit: str = QUERY_LAWSUIT,
    catalog: dict[str, CatalogEntry] = CATALOG,
) -> list[str]:
    precedents = PrecedentSearch(cases, catalog).select_precedents(ruling, lawsuit)
    return [case.case_id for case in precedents]


def test_next_most_similar_case_fills_the_slot_when_no_rare_obf_qualifies() -> None:
    assert selected_ids(SIMILAR_CASES) == ["1", "2", "3", "4", "5"]


def test_rare_obf_slot_brings_the_best_case_of_the_first_uncovered_catalog_code() -> None:
    cases = [*SIMILAR_CASES, make_case("6", "intime-se a ré", {"617"})]

    assert selected_ids(cases) == ["1", "2", "3", "4", "6"]


def rare_cases(count: int) -> list[Case]:
    return [make_case(f"r{number}", "intime-se a ré", {"617"}) for number in range(count)]


def test_obf_with_more_than_ten_examples_does_not_take_the_slot() -> None:
    assert selected_ids([*SIMILAR_CASES, *rare_cases(11)]) == ["1", "2", "3", "4", "5"]


def test_obf_with_exactly_ten_examples_takes_the_slot() -> None:
    assert selected_ids([*SIMILAR_CASES, *rare_cases(10)]) == ["1", "2", "3", "4", "r0"]


def test_cases_from_the_queried_lawsuit_never_become_precedents() -> None:
    cases = [
        *SIMILAR_CASES,
        make_case("6", "intime-se a ré", {"617"}, lawsuit="11"),
        make_case("7", "religue a energia tarde", {"208"}),
    ]

    assert selected_ids(cases, lawsuit="11") == ["2", "3", "4", "5", "7"]


def test_examples_from_the_queried_lawsuit_do_not_count_toward_the_limit() -> None:
    cases = [
        *SIMILAR_CASES,
        *rare_cases(10),
        make_case("6", "intime-se a ré", {"617"}, lawsuit=QUERY_LAWSUIT),
    ]

    assert selected_ids(cases) == ["1", "2", "3", "4", "r0"]


def test_slot_skips_obfs_already_covered_by_the_main_precedents() -> None:
    cases = [
        *SIMILAR_CASES[:3],
        make_case("4", "religue a energia logo", {"208", "617"}),
        SIMILAR_CASES[4],
        make_case("6", "intime-se a ré", {"617"}),
        make_case("8", "intime-se a ré", {"209"}),
    ]

    assert selected_ids(cases) == ["1", "2", "3", "4", "8"]


def test_only_the_top_five_catalog_codes_compete_for_the_slot() -> None:
    catalog = {
        code: CatalogEntry(code, f"Religar a energia {area}", "Restabelecer o fornecimento")
        for code, area in [
            ("208", "residencial"),
            ("801", "urbana"),
            ("802", "rural"),
            ("803", "comercial"),
            ("804", "industrial"),
        ]
    }
    catalog["617"] = CatalogEntry("617", "Pagar multa diária", "Multa por descumprimento")
    cases = [*SIMILAR_CASES, make_case("6", "intime-se a ré", {"617"})]

    assert selected_ids(cases, ruling="Religue a energia", catalog=catalog) == [
        "1",
        "2",
        "3",
        "4",
        "5",
    ]


def test_query_and_cases_are_cleaned_before_matching() -> None:
    cases = [
        make_case("1", "intime-se a ré", {"208"}),
        make_case("2", "fixo o valor da causa", {"208"}),
    ]

    assert selected_ids(cases, ruling="Pague R$ 500,00") == ["2", "1"]


def test_queried_lawsuit_is_excluded_even_when_formatted() -> None:
    cases = [
        make_case("1", "religue a energia", {"208"}, lawsuit="00012345620248120001"),
        *SIMILAR_CASES[1:],
        make_case("7", "religue a energia tarde", {"208"}),
    ]

    assert selected_ids(cases, lawsuit="0001234-56.2024.8.12.0001") == ["2", "3", "4", "5", "7"]


def test_slot_case_never_repeats_a_main_precedent() -> None:
    cases = [*SIMILAR_CASES[:4], make_case("5", "religue a energia cedo", {"208", "617"})]

    ids = selected_ids(cases)

    assert ids == ["1", "2", "3", "4", "5"]
    assert len(set(ids)) == len(ids)


def selected_slots(cases: list[Case]) -> list[tuple[str, Slot]]:
    precedents = PrecedentSearch(cases, CATALOG).select_slotted_precedents(QUERY, QUERY_LAWSUIT)
    return [(precedent.case.case_id, precedent.slot) for precedent in precedents]


def test_case_brought_by_the_rare_obf_slot_is_marked_as_such() -> None:
    cases = [*SIMILAR_CASES, make_case("6", "intime-se a ré", {"617"})]

    assert selected_slots(cases) == [
        ("1", Slot.BM25),
        ("2", Slot.BM25),
        ("3", Slot.BM25),
        ("4", Slot.BM25),
        ("6", Slot.RARE_OBF),
    ]


def test_next_most_similar_case_in_the_slot_is_marked_as_search() -> None:
    assert selected_slots(SIMILAR_CASES)[-1] == ("5", Slot.BM25)

import pytest

from enovaia.data import Case, CatalogEntry
from enovaia.generation.answer import ModelAnswer, ModelIndication
from enovaia.indication import Band, CheckedAnswer, check_answer

CATALOG = {
    code: CatalogEntry(code, f"Descrição da {code}", f"Orientação da {code}")
    for code in ("208", "209", "617", "618", "619", "679", "692", "700", "800")
}

RULING = (
    "Concedo a tutela.\n\nReligue a energia da autora em 24 horas, "
    "pague R$ 1.500,00 e exclua o nome dos cadastros."
)


def make_precedents(*obf_sets: set[str]) -> list[Case]:
    return [
        Case(
            case_id=str(number),
            lawsuit=f"1{number}",
            decision_type="Liminar",
            ruling="religue a energia",
            obfs=frozenset(obfs),
        )
        for number, obfs in enumerate(obf_sets, start=1)
    ]


NO_VOTES = make_precedents(set(), set(), set(), set(), set())


def make_answer(*items: tuple[str, str], abstained: bool = False) -> ModelAnswer:
    return ModelAnswer(
        orders=["Religar a energia"],
        indications=[
            ModelIndication(
                code=code, justification=f"Motivo da {code}", confidence=90, excerpt=quote
            )
            for code, quote in items
        ],
        abstained=abstained,
        abstention_reason="Não é um dispositivo" if abstained else None,
    )


def check(answer: ModelAnswer, precedents: list[Case] = NO_VOTES) -> CheckedAnswer:
    return check_answer(answer, RULING, precedents, CATALOG)


def codes(checked: CheckedAnswer) -> list[str]:
    return [indication.code for indication in checked.indications]


def test_codes_outside_the_catalog_are_dropped_and_recorded() -> None:
    checked = check(make_answer(("999", "religue a energia"), (" 700 ", "exclua o nome")))

    assert codes(checked) == ["700"]
    assert checked.unknown_codes == ("999",)


def test_a_repeated_code_counts_once() -> None:
    checked = check(make_answer(("700", "exclua o nome"), ("700", "dos cadastros")))

    assert codes(checked) == ["700"]
    assert checked.indications[0].excerpt == "exclua o nome"


def test_indication_carries_the_catalog_description_and_the_model_reasoning() -> None:
    indication = check(make_answer(("700", "exclua o nome"))).indications[0]

    assert indication.description == "Descrição da 700"
    assert indication.justification == "Motivo da 700"
    assert indication.confidence == 90


def test_excerpt_is_found_regardless_of_case_and_spacing() -> None:
    quote = "RELIGUE a  energia\nda autora"

    checked = check(make_answer(("692", quote)))

    assert checked.indications[0].excerpt == quote


def test_excerpt_is_looked_up_in_the_cleaned_ruling_the_model_read() -> None:
    checked = check(make_answer(("692", "pague valor e exclua")))

    assert checked.indications[0].excerpt == "pague valor e exclua"


def test_excerpt_missing_from_the_ruling_is_not_shown_but_the_obf_stays() -> None:
    checked = check(make_answer(("692", "religue imediatamente"), ("700", "")))

    assert codes(checked) == ["692", "700"]
    assert [indication.excerpt for indication in checked.indications] == [None, None]


def test_missing_half_of_a_pair_is_completed_right_after_it() -> None:
    checked = check(make_answer(("208", "religue a energia"), ("700", "exclua o nome")))

    assert codes(checked) == ["208", "209", "700"]
    indicated, completed = checked.indications[:2]
    assert not indicated.completed_pair
    assert completed.completed_pair
    assert completed.description == "Descrição da 209"
    assert completed.justification == (
        "Completa o par com a 208: os dois códigos do par são sempre indicados juntos."
    )
    assert completed.confidence is None
    assert completed.excerpt == "religue a energia"


@pytest.mark.parametrize(
    ("indicated", "partner"),
    [("209", "208"), ("617", "618"), ("618", "617"), ("619", "679"), ("679", "619")],
)
def test_every_pair_is_completed_from_either_side(indicated: str, partner: str) -> None:
    checked = check(make_answer((indicated, "religue a energia")))

    assert codes(checked) == [indicated, partner]


def test_pair_indicated_whole_is_not_marked_as_completed() -> None:
    checked = check(make_answer(("209", "religue a energia"), ("208", "religue a energia")))

    assert codes(checked) == ["209", "208"]
    assert not any(indication.completed_pair for indication in checked.indications)


def precedents_with(code: str, votes: int) -> list[Case]:
    return make_precedents(*([{code}] * votes + [set()] * (5 - votes)))


@pytest.mark.parametrize(
    ("votes", "band"),
    [
        (5, Band.HIGH),
        (4, Band.HIGH),
        (3, Band.MEDIUM),
        (2, Band.MEDIUM),
        (1, Band.LOW),
        (0, Band.LOW),
    ],
)
def test_band_follows_how_many_of_the_five_precedents_have_the_obf(votes: int, band: Band) -> None:
    checked = check(make_answer(("700", "exclua o nome")), precedents_with("700", votes))

    assert checked.indications[0].votes == votes
    assert checked.indications[0].band == band


def test_obf_without_any_vote_is_flagged_as_without_precedent() -> None:
    answer = make_answer(("700", "exclua o nome"), ("692", "religue a energia"))

    checked = check(answer, precedents_with("692", 1))

    assert [indication.without_precedent for indication in checked.indications] == [True, False]


def test_completed_pair_gets_its_own_votes() -> None:
    precedents = make_precedents({"208", "209"}, {"209"}, {"209"}, {"209"}, set())

    checked = check(make_answer(("208", "religue a energia")), precedents)

    assert [(i.code, i.votes, i.band) for i in checked.indications] == [
        ("208", 1, Band.LOW),
        ("209", 4, Band.HIGH),
    ]


def test_lowest_band_comes_first() -> None:
    precedents = make_precedents({"700", "692"}, {"700", "692"}, {"700"}, {"700"}, set())
    answer = make_answer(
        ("700", "exclua o nome"), ("692", "religue a energia"), ("800", "pague valor")
    )

    checked = check(answer, precedents)

    assert codes(checked) == ["800", "692", "700"]


def test_obfs_left_out_with_three_or_more_votes_become_suggestions_to_check() -> None:
    precedents = make_precedents(
        {"700", "692"}, {"700", "692"}, {"700", "692", "617"}, {"700", "617"}, set()
    )

    checked = check(make_answer(("800", "pague valor")), precedents)

    assert codes(checked) == ["800"]
    assert [(s.code, s.description, s.votes) for s in checked.suggestions_to_check] == [
        ("700", "Descrição da 700", 4),
        ("692", "Descrição da 692", 3),
    ]


def test_code_already_indicated_or_completed_by_a_pair_is_not_suggested() -> None:
    precedents = make_precedents(*[{"208", "209"}] * 4, set())

    checked = check(make_answer(("208", "religue a energia")), precedents)

    assert checked.suggestions_to_check == ()


def test_abstention_keeps_the_reason_without_indications_or_suggestions() -> None:
    answer = make_answer(("700", "exclua o nome"), abstained=True)

    checked = check(answer, precedents_with("692", 5))

    assert checked.abstained
    assert checked.abstention_reason == "Não é um dispositivo"
    assert checked.indications == ()
    assert checked.suggestions_to_check == ()


def test_answer_without_abstention_keeps_the_orders_from_the_model() -> None:
    checked = check(make_answer(("700", "exclua o nome")))

    assert not checked.abstained
    assert checked.abstention_reason is None
    assert checked.orders == ("Religar a energia",)

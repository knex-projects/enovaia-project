from enovaia.data import Case, CatalogEntry
from enovaia.generation.answer import ModelAnswer, ModelIndication
from enovaia.indication import CheckedAnswer, check_answer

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

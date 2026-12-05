from enovaia.data import Case, CatalogEntry
from enovaia.generation.prompt import build_instructions, build_user_input

CATALOG = {
    "208": CatalogEntry("208", "Religar a unidade consumidora", "Restabelecer o fornecimento"),
    "209": CatalogEntry("209", "Abster-se de suspender o fornecimento", "Não cortar a energia"),
    "617": CatalogEntry("617", "Pagar multa diária", "Multa por descumprimento"),
}


def make_case(case_id: str, ruling: str, obfs: set[str]) -> Case:
    return Case(
        case_id=case_id,
        lawsuit=f"1{case_id}",
        decision_type="Liminar",
        ruling=ruling,
        obfs=frozenset(obfs),
    )


def test_instructions_carry_the_catalog_in_order_and_then_the_business_rules() -> None:
    instructions = build_instructions(CATALOG)

    religar = instructions.index("208 - Religar a unidade consumidora: Restabelecer o fornecimento")
    abster = instructions.index("209 - Abster-se de suspender o fornecimento: Não cortar a energia")
    multa = instructions.index("617 - Pagar multa diária: Multa por descumprimento")
    rules = instructions.index("Regras de negócio:")
    assert religar < abster < multa < rules


def test_instructions_tell_the_model_to_follow_the_experts_in_the_precedents() -> None:
    instructions = build_instructions(CATALOG)

    assert "indique para ela as mesmas OBFs que o especialista indicou" in instructions
    assert "Não copie OBFs de determinações que o dispositivo novo não traz" in instructions


def test_user_input_lists_precedents_in_order_and_the_new_ruling_last() -> None:
    precedents = [
        make_case("1", "religue a energia", {"209", "208"}),
        make_case("2", "pague a multa", {"617"}),
    ]

    user_input = build_user_input("Religue a energia da autora", precedents, CATALOG)

    assert user_input == (
        "Precedentes (casos parecidos, do mais para o menos parecido):\n\n"
        "Precedente 1\nDispositivo:\nreligue a energia\n"
        "OBFs indicadas pelo especialista: 208 - Religar a unidade consumidora; "
        "209 - Abster-se de suspender o fornecimento\n\n"
        "Precedente 2\nDispositivo:\npague a multa\n"
        "OBFs indicadas pelo especialista: 617 - Pagar multa diária\n\n"
        "Dispositivo novo para analisar:\nReligue a energia da autora"
    )


def test_user_input_without_precedents_says_none_is_available() -> None:
    user_input = build_user_input("Religue a energia", [], CATALOG)

    assert user_input == (
        "Nenhum precedente disponível.\n\nDispositivo novo para analisar:\nReligue a energia"
    )


def test_precedent_without_obf_is_shown_as_sent_to_human_review() -> None:
    user_input = build_user_input("Religue a energia", [make_case("1", "cite-se", set())], CATALOG)

    assert "OBFs indicadas pelo especialista: nenhuma (caso enviado para análise humana)" in (
        user_input
    )


def test_rulings_are_cleaned_before_entering_the_prompt() -> None:
    ruling = "Processo 0801234-56.2023.8.10.0001: pague R$ 1.500,00 e cumpra a 208"
    precedents = [make_case("1", ruling, {"208"})]

    user_input = build_user_input(ruling, precedents, CATALOG)

    assert "0801234-56.2023.8.10.0001" not in user_input
    assert "R$" not in user_input
    assert "cumpra a 208" not in user_input
    assert user_input.count(" valor ") == 2

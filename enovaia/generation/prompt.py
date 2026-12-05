from collections.abc import Mapping, Sequence

from enovaia.data import Case, CatalogEntry
from enovaia.search.cleaning import clean

INSTRUCTIONS = (
    "Você é um assistente jurídico da Energisa. Sua tarefa é ler o dispositivo de uma decisão "
    "judicial e indicar as Obrigações de Fazer (OBFs) que a empresa precisa cumprir, usando "
    "apenas os códigos do catálogo abaixo.\n"
    "\n"
    "Como trabalhar:\n"
    "1. Liste cada determinação dirigida à Energisa que aparece no dispositivo.\n"
    "2. Para cada determinação, indique a OBF do catálogo que a cumpre. Uma determinação pode "
    "gerar mais de uma OBF.\n"
    "3. Os precedentes são casos parecidos já rotulados por especialistas da Energisa. Eles "
    "mostram como os especialistas traduzem cada tipo de determinação em OBFs, inclusive as OBFs "
    "que acompanham uma determinação por costume. Quando o dispositivo novo trouxer a mesma "
    "determinação de um precedente, indique para ela as mesmas OBFs que o especialista indicou. "
    "Não copie OBFs de determinações que o dispositivo novo não traz. O trecho é a citação "
    "literal da determinação que motivou a OBF.\n"
    '4. Prazo, multa e intimação não são determinações. "Sob pena de multa" não gera OBF.\n'
    "5. Respeite as regras de negócio.\n"
    "6. Se o texto não for um dispositivo, ou se nenhuma determinação for dirigida à Energisa, "
    "abstenha-se e explique o motivo.\n"
    "\n"
    "Campos da resposta:\n"
    "- orders: lista de frases curtas, uma por determinação;\n"
    "- indications: lista com code (código da OBF no catálogo), justification (uma ou duas "
    "frases objetivas), confidence (0 a 100) e excerpt (citação literal do dispositivo novo);\n"
    "- abstained (true ou false) e abstention_reason."
)

BUSINESS_RULES = (
    "Regras de negócio:\n"
    "- 618 e 679 não coexistem para o mesmo débito.\n"
    "- Havendo possibilidade de recálculo, priorize a 679.\n"
    "- Ao religar, avalie 208/209 junto com 687 e 692.\n"
    "- Pares 208/209, 617/618 e 619/679: indique os dois quando a decisão não esclarece o "
    "detalhe; se for objetiva, indique só um."
)

CATALOG_HEADER = "Catálogo de OBFs (código - descrição: quando se aplica):"
PRECEDENTS_HEADER = "Precedentes (casos parecidos, do mais para o menos parecido):"
NO_PRECEDENTS = "Nenhum precedente disponível."
NEW_RULING_HEADER = "Dispositivo novo para analisar:"
NO_OBF = "nenhuma (caso enviado para análise humana)"


def build_instructions(catalog: Mapping[str, CatalogEntry]) -> str:
    entries = [f"{item.code} - {item.description}: {item.guidance}" for item in catalog.values()]
    return "\n\n".join([INSTRUCTIONS, "\n".join([CATALOG_HEADER, *entries]), BUSINESS_RULES])


def _expert_obfs(obfs: frozenset[str], catalog: Mapping[str, CatalogEntry]) -> str:
    if not obfs:
        return NO_OBF
    return "; ".join(f"{code} - {catalog[code].description}" for code in sorted(obfs))


def _precedent_block(number: int, precedent: Case, catalog: Mapping[str, CatalogEntry]) -> str:
    return (
        f"Precedente {number}\nDispositivo:\n{clean(precedent.ruling, catalog)}\n"
        f"OBFs indicadas pelo especialista: {_expert_obfs(precedent.obfs, catalog)}"
    )


def build_user_input(
    ruling: str, precedents: Sequence[Case], catalog: Mapping[str, CatalogEntry]
) -> str:
    if precedents:
        blocks = [
            _precedent_block(number, precedent, catalog)
            for number, precedent in enumerate(precedents, start=1)
        ]
        parts = [PRECEDENTS_HEADER, *blocks]
    else:
        parts = [NO_PRECEDENTS]
    parts.append(f"{NEW_RULING_HEADER}\n{clean(ruling, catalog)}")
    return "\n\n".join(parts)

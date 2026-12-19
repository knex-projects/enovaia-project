import hashlib
from collections.abc import Iterator

import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import APIConnectionError, OpenAIError

from enovaia.api import app, get_active_base, get_connection, get_llm
from enovaia.config import Settings
from enovaia.data import Case, CatalogEntry
from enovaia.database import (
    create_schema,
    load_active_cases,
    save_blocked_lawsuits,
    save_cases,
    save_catalog,
    save_version,
)
from enovaia.generation.answer import ModelAnswer, ModelIndication
from enovaia.generation.llm import GenerationError, Usage
from enovaia.generation.prompt import build_instructions
from enovaia.indication import PAIR_JUSTIFICATION
from enovaia.search.precedents import PrecedentSearch
from enovaia.suggestions import ActiveBase

CATALOG = {
    code: CatalogEntry(code, f"Descrição da {code}", f"Orientação da {code}")
    for code in ("208", "209", "617", "692")
}

CASES = [
    Case("1", "101", "Liminar", "Religue a energia da unidade.", frozenset({"208", "692"})),
    Case("2", "102", "Liminar", "Religue a energia hoje.", frozenset({"208", "692"})),
    Case("3", "103", "Liminar", "Religue a energia agora.", frozenset({"208", "692"})),
    Case("4", "104", "Sentença", "Pague a multa diária.", frozenset({"617"})),
    Case("5", "105", "Sentença", "Intime-se a ré.", frozenset({"617"})),
]

RULING = "Religue a energia da autora."
RECONNECTION = ModelAnswer(
    orders=["Religar a energia"],
    indications=[
        ModelIndication(
            code="208", justification="Manda religar.", confidence=90, excerpt="Religue a energia"
        )
    ],
    abstained=False,
    abstention_reason=None,
)


class FakeLlm:
    model = "gpt-6-luna"

    def __init__(self, failure: Exception | None = None) -> None:
        self.failure = failure
        self.inputs: list[str] = []

    def generate(self, instructions: str, user_input: str) -> tuple[ModelAnswer, Usage]:
        self.inputs.append(user_input)
        if self.failure is not None:
            raise self.failure
        return RECONNECTION, Usage("gpt-6-luna-2026-11-01", 1000, 400, 200)


@pytest.fixture
def base(connection):
    create_schema(connection)
    save_catalog(connection, CATALOG, pairs=(), exclusions=())
    case_ids = save_cases(connection, CASES, source="seed", author="energisa")
    save_version(connection, reason="seed", author="energisa", added=case_ids)
    return connection


@pytest.fixture
def llm() -> FakeLlm:
    return FakeLlm()


@pytest.fixture
def client(base, llm) -> Iterator[TestClient]:
    active_base = ActiveBase()
    app.dependency_overrides = {
        get_connection: lambda: base,
        get_llm: lambda: llm,
        get_active_base: lambda: active_base,
    }
    yield TestClient(app)
    app.dependency_overrides = {}


def test_health_returns_ok():
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_indication_returns_the_checked_obfs_with_band_votes_and_suggestions_to_check(client):
    response = client.post("/v1/indications", json={"ruling": RULING, "lawsuit": "999"})

    assert response.status_code == 200
    body = response.json()
    indications = {item.pop("code"): item for item in body["indications"]}
    assert indications["208"] == {
        "description": "Descrição da 208",
        "justification": "Manda religar.",
        "band": "medium",
        "votes": 3,
        "excerpt": "Religue a energia",
        "completed_pair": False,
    }
    assert indications["209"]["band"] == "low"
    assert body["suggestions_to_check"] == [
        {"code": "692", "description": "Descrição da 692", "votes": 3}
    ]
    assert body["abstained"] is False
    assert body["abstention_reason"] is None
    assert body["base_version_id"] == 1
    assert body["model"] == "gpt-6-luna"
    assert isinstance(body["suggestion_id"], int)


def test_indication_marks_the_obf_added_to_complete_a_pair(client):
    response = client.post("/v1/indications", json={"ruling": RULING, "lawsuit": "999"})

    completed = {item["code"]: item["completed_pair"] for item in response.json()["indications"]}
    assert completed == {"208": False, "209": True}


def indicate(client: TestClient, ruling: str = RULING, lawsuit: str | None = "999") -> int:
    response = client.post("/v1/indications", json={"ruling": ruling, "lawsuit": lawsuit})
    assert response.status_code == 200
    return response.json()["suggestion_id"]


def test_indication_records_the_suggestion_with_version_model_prompt_tokens_cost_and_time(
    client, base
):
    suggestion_id = indicate(client, lawsuit="0000999-00.2025")

    row = base.execute(
        "SELECT ruling, lawsuit, base_version_id, model, prompt_hash, abstained,"
        " abstention_reason, input_tokens, output_tokens, cost_usd, latency_ms, outcome"
        " FROM suggestion WHERE id = %s",
        (suggestion_id,),
    ).fetchone()

    prompt_hash = hashlib.sha256(build_instructions(CATALOG).encode()).hexdigest()
    assert row[:9] == (
        RULING,
        "0000999002025",
        1,
        "gpt-6-luna",
        prompt_hash,
        False,
        None,
        1000,
        200,
    )
    assert float(row[9]) == pytest.approx((600 * 0.10 + 400 * 0.01 + 200 * 0.50) / 1e6)
    assert row[10] >= 0
    assert row[11] is None


def test_indication_records_the_five_precedents_with_rank_and_slot(client, base):
    expected = PrecedentSearch(load_active_cases(base), CATALOG).select_slotted_precedents(
        RULING, "999"
    )

    suggestion_id = indicate(client)

    rows = base.execute(
        "SELECT case_id, rank, slot FROM suggestion_precedent"
        " WHERE suggestion_id = %s ORDER BY rank",
        (suggestion_id,),
    ).fetchall()
    assert len(rows) == 5
    assert rows == [
        (int(precedent.case.case_id), rank, precedent.slot.value)
        for rank, precedent in enumerate(expected, start=1)
    ]


def test_indication_records_indicated_obfs_and_suggestions_to_check(client, base):
    suggestion_id = indicate(client)

    rows = base.execute(
        "SELECT obf_code, kind, justification, excerpt, votes, band, declared_confidence"
        " FROM suggestion_obf WHERE suggestion_id = %s ORDER BY obf_code",
        (suggestion_id,),
    ).fetchall()
    assert rows == [
        ("208", "indicated", "Manda religar.", "Religue a energia", 3, "medium", 90),
        (
            "209",
            "indicated",
            PAIR_JUSTIFICATION.format(code="208"),
            "Religue a energia",
            0,
            "low",
            None,
        ),
        ("692", "to_check", None, None, 3, None, None),
    ]


def suggestion_count(connection) -> int:
    return connection.execute("SELECT count(*) FROM suggestion").fetchone()[0]


@pytest.mark.parametrize("ruling", ["", "   "])
def test_empty_ruling_is_refused_and_saves_nothing(client, base, llm, ruling):
    response = client.post("/v1/indications", json={"ruling": ruling})

    assert response.status_code == 422
    assert llm.inputs == []
    assert suggestion_count(base) == 0


LLM_ERRORS = [
    GenerationError("no structured answer (status incomplete)"),
    APIConnectionError(request=httpx2.Request("POST", "https://llm.test")),
    OpenAIError("The api_key client option must be set"),
]


@pytest.mark.parametrize("llm", [FakeLlm(error) for error in LLM_ERRORS])
def test_llm_failure_answers_503_and_saves_nothing(client, base, llm):
    response = client.post("/v1/indications", json={"ruling": RULING})

    assert response.status_code == 503
    assert suggestion_count(base) == 0


def test_llm_without_an_api_key_answers_503_and_saves_nothing(client, base, monkeypatch):
    settings = Settings(database_url="postgresql://unused", llm_api_key=None)
    monkeypatch.setattr("enovaia.api.get_settings", lambda: settings)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    del app.dependency_overrides[get_llm]

    response = client.post("/v1/indications", json={"ruling": RULING})

    assert response.status_code == 503
    assert suggestion_count(base) == 0


def test_search_is_rebuilt_when_the_base_version_changes(client, base):
    indicate(client)
    newcomer = Case("6", "106", "Liminar", "Religue a energia da autora já.", frozenset({"208"}))
    [newcomer_id] = save_cases(base, [newcomer], source="seed", author="energisa")
    save_version(base, reason="seed", author="energisa", added=[newcomer_id])

    response = client.post("/v1/indications", json={"ruling": RULING, "lawsuit": "999"})

    precedent_ids = base.execute(
        "SELECT case_id FROM suggestion_precedent WHERE suggestion_id = %s",
        (response.json()["suggestion_id"],),
    ).fetchall()
    assert response.json()["base_version_id"] == 2
    assert (newcomer_id,) in precedent_ids


def correct(client: TestClient, suggestion_id: int, obfs: list[str], **fields):
    payload = {"suggestion_id": suggestion_id, "obfs": obfs, "reviewer": "Ana", **fields}
    return client.post("/v1/corrections", json=payload)


def review_of(connection, suggestion_id: int) -> tuple:
    return connection.execute(
        "SELECT outcome, reviewer, reviewed_at IS NOT NULL FROM suggestion WHERE id = %s",
        (suggestion_id,),
    ).fetchone()


def counts(connection) -> tuple[int, int]:
    return connection.execute(
        "SELECT (SELECT count(*) FROM cases), (SELECT count(*) FROM base_version)"
    ).fetchone()


def test_correction_with_the_indicated_obfs_records_the_acceptance_without_a_new_case(client, base):
    suggestion_id = indicate(client)
    before = counts(base)

    response = correct(client, suggestion_id, ["209", "208"])

    assert response.status_code == 200
    assert response.json() == {"outcome": "accepted", "case_id": None}
    assert review_of(base, suggestion_id) == ("accepted", "Ana", True)
    assert counts(base) == before


def test_correction_with_other_obfs_saves_a_case_linked_to_the_suggestion(client, base):
    suggestion_id = indicate(client)

    response = correct(client, suggestion_id, ["208"])

    assert response.status_code == 200
    case_id = response.json()["case_id"]
    assert response.json() == {"outcome": "corrected", "case_id": case_id}
    assert review_of(base, suggestion_id) == ("corrected", "Ana", True)
    saved = base.execute(
        "SELECT cases.ruling, cases.lawsuit, cases.source, cases.author, cases.suggestion_id,"
        " array_agg(case_obf.obf_code)"
        " FROM cases JOIN case_obf ON case_obf.case_id = cases.id"
        " WHERE cases.id = %s GROUP BY cases.id",
        (case_id,),
    ).fetchone()
    assert saved == (RULING, "999", "correction", "Ana", suggestion_id, ["208"])


def test_next_indication_can_take_the_corrected_case_as_a_precedent(client, base):
    case_id = correct(client, indicate(client), ["208"]).json()["case_id"]

    next_id = indicate(client, lawsuit="888")

    precedent_ids = base.execute(
        "SELECT case_id FROM suggestion_precedent WHERE suggestion_id = %s", (next_id,)
    ).fetchall()
    assert (case_id,) in precedent_ids


def test_correction_takes_the_lawsuit_from_the_request_when_the_suggestion_has_none(client, base):
    suggestion_id = indicate(client, lawsuit=None)

    case_id = correct(client, suggestion_id, ["208"], lawsuit="0000777-00.2025").json()["case_id"]

    lawsuit = base.execute("SELECT lawsuit FROM cases WHERE id = %s", (case_id,)).fetchone()
    assert lawsuit == ("0000777002025",)


def assert_refused(response, connection, suggestion_id: int, before: tuple[int, int]) -> None:
    assert response.status_code == 422
    assert review_of(connection, suggestion_id) == (None, None, False)
    assert counts(connection) == before


def test_correction_without_any_lawsuit_is_refused_and_saves_nothing(client, base):
    suggestion_id = indicate(client, lawsuit=None)
    before = counts(base)

    assert_refused(correct(client, suggestion_id, ["208"]), base, suggestion_id, before)


def test_correction_from_a_blocked_lawsuit_is_refused_and_saves_nothing(client, base):
    suggestion_id = indicate(client)
    save_blocked_lawsuits(base, ["999"])
    before = counts(base)

    assert_refused(correct(client, suggestion_id, ["208"]), base, suggestion_id, before)


def test_correction_with_an_obf_outside_the_catalog_is_refused_and_saves_nothing(client, base):
    suggestion_id = indicate(client)
    before = counts(base)

    response = correct(client, suggestion_id, ["208", "999"])

    assert_refused(response, base, suggestion_id, before)


def test_correction_without_a_reviewer_name_is_refused_and_saves_nothing(client, base):
    suggestion_id = indicate(client)
    before = counts(base)

    response = correct(client, suggestion_id, ["208"], reviewer="  ")

    assert_refused(response, base, suggestion_id, before)


def test_correction_with_the_text_of_an_active_case_and_other_obfs_answers_409_with_the_cases(
    client, base
):
    suggestion_id = indicate(client, ruling=CASES[0].ruling)
    [conflicting_id] = [
        int(case.case_id) for case in load_active_cases(base) if case.ruling == CASES[0].ruling
    ]
    before = counts(base)

    response = correct(client, suggestion_id, ["208"])

    assert response.status_code == 409
    assert response.json()["detail"]["conflicting_cases"] == [
        {"case_id": conflicting_id, "lawsuit": "101", "obfs": ["208", "692"]}
    ]
    assert review_of(base, suggestion_id) == (None, None, False)
    assert counts(base) == before


def test_confirmed_conflict_takes_the_old_case_out_of_the_search(client, base):
    suggestion_id = indicate(client, ruling=CASES[0].ruling)
    [conflicting_id] = [
        int(case.case_id) for case in load_active_cases(base) if case.ruling == CASES[0].ruling
    ]

    response = correct(client, suggestion_id, ["208"], supersedes_case_id=conflicting_id)

    assert response.status_code == 200
    active_ids = [int(case.case_id) for case in load_active_cases(base)]
    assert conflicting_id not in active_ids
    assert response.json()["case_id"] in active_ids


def test_correction_of_an_unknown_suggestion_answers_404(client, base):
    before = counts(base)

    response = correct(client, 404404, ["208"])

    assert response.status_code == 404
    assert counts(base) == before


def test_second_review_of_a_suggestion_answers_409_and_keeps_the_first(client, base):
    suggestion_id = indicate(client)
    correct(client, suggestion_id, ["208", "209"])
    before = counts(base)

    response = correct(client, suggestion_id, ["208"], reviewer="Bia")

    assert response.status_code == 409
    assert review_of(base, suggestion_id) == ("accepted", "Ana", True)
    assert counts(base) == before


def test_both_endpoints_are_described_in_the_openapi_document():
    client = TestClient(app)

    paths = client.get("/openapi.json").json()["paths"]

    assert paths["/v1/indications"]["post"]["requestBody"]
    assert paths["/v1/corrections"]["post"]["requestBody"]
    assert "200" in paths["/v1/indications"]["post"]["responses"]
    assert "200" in paths["/v1/corrections"]["post"]["responses"]
    assert client.get("/docs").status_code == 200


def test_correction_without_obfs_is_saved_like_the_cases_sent_to_human_review(client, base):
    suggestion_id = indicate(client)

    response = correct(client, suggestion_id, [])

    assert response.json()["outcome"] == "corrected"
    obfs = base.execute(
        "SELECT count(*) FROM case_obf WHERE case_id = %s", (response.json()["case_id"],)
    ).fetchone()
    assert obfs == (0,)


def test_catalog_lists_the_obfs_in_load_order_with_code_and_description(client):
    response = client.get("/v1/obfs")

    assert response.status_code == 200
    listed = [(item["code"], item["description"]) for item in response.json()]
    assert listed == [(code, entry.description) for code, entry in CATALOG.items()]


def test_catalog_points_each_code_of_a_pair_to_its_partner(client):
    partners = {item["code"]: item["partner"] for item in client.get("/v1/obfs").json()}

    assert partners["208"] == "209"
    assert partners["209"] == "208"
    assert partners["692"] is None


def test_catalog_leaves_the_partner_empty_when_it_is_outside_the_catalog(client):
    partners = {item["code"]: item["partner"] for item in client.get("/v1/obfs").json()}

    assert "618" not in CATALOG
    assert partners["617"] is None


@pytest.fixture
def client_without_catalog(connection) -> Iterator[TestClient]:
    create_schema(connection)
    app.dependency_overrides = {get_connection: lambda: connection}
    yield TestClient(app)
    app.dependency_overrides = {}


def test_catalog_is_an_empty_list_when_no_obf_was_loaded(client_without_catalog):
    response = client_without_catalog.get("/v1/obfs")

    assert response.status_code == 200
    assert response.json() == []


def test_catalog_endpoint_is_described_in_the_openapi_document():
    paths = TestClient(app).get("/openapi.json").json()["paths"]

    listed = paths["/v1/obfs"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert listed["items"]["$ref"].endswith("/CatalogObf")


def test_root_serves_the_interface_page():
    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<title>Enova AI</title>" in response.text


def test_api_routes_keep_answering_beside_the_interface(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/v1/obfs").status_code == 200
    assert client.get("/docs").status_code == 200

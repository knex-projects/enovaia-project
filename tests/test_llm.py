from types import SimpleNamespace
from typing import Any

import pytest

from enovaia.config import Settings
from enovaia.generation import llm
from enovaia.generation.answer import ModelAnswer, ModelIndication
from enovaia.generation.llm import GenerationError, LlmClient, Usage, cost_in_dollars

ANSWER = ModelAnswer(
    orders=["Religar a energia da autora"],
    indications=[
        ModelIndication(
            code="208",
            justification="A decisão manda religar a energia.",
            confidence=95,
            excerpt="religue a energia",
        )
    ],
    abstained=False,
    abstention_reason=None,
)


def make_response(answer: ModelAnswer | None, status: str = "completed") -> SimpleNamespace:
    return SimpleNamespace(
        output_parsed=answer,
        status=status,
        model="gpt-6-luna-2026-11-01",
        usage=SimpleNamespace(
            input_tokens=1200,
            input_tokens_details=SimpleNamespace(cached_tokens=1000),
            output_tokens=150,
        ),
    )


class FakeResponses:
    def __init__(self, response: SimpleNamespace) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def parse(self, **arguments: Any) -> SimpleNamespace:
        self.calls.append(arguments)
        return self.response


class FakeOpenAI:
    def __init__(self, response: SimpleNamespace) -> None:
        self.responses = FakeResponses(response)


def test_generate_sends_model_prompt_and_schema_without_storing_the_text() -> None:
    fake = FakeOpenAI(make_response(ANSWER))

    LlmClient(fake, "gpt-6-luna").generate("instructions", "user input")

    assert fake.responses.calls == [
        {
            "model": "gpt-6-luna",
            "instructions": "instructions",
            "input": "user input",
            "text_format": ModelAnswer,
            "store": False,
        }
    ]


def test_generate_returns_the_answer_and_the_token_usage() -> None:
    answer, usage = LlmClient(FakeOpenAI(make_response(ANSWER)), "gpt-6-luna").generate("i", "u")

    assert answer == ANSWER
    assert usage == Usage(
        model="gpt-6-luna-2026-11-01",
        input_tokens=1200,
        cached_input_tokens=1000,
        output_tokens=150,
    )


def test_generate_without_a_structured_answer_raises() -> None:
    client = LlmClient(FakeOpenAI(make_response(None, status="incomplete")), "gpt-6-luna")

    with pytest.raises(GenerationError, match="incomplete"):
        client.generate("instructions", "user input")


def test_client_from_settings_uses_the_configured_model_key_and_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: dict[str, Any] = {}

    def fake_openai(**arguments: Any) -> FakeOpenAI:
        created.update(arguments)
        return FakeOpenAI(make_response(ANSWER))

    monkeypatch.setattr(llm, "OpenAI", fake_openai)
    settings = Settings(
        _env_file=None,
        database_url="postgresql://localhost/db",
        llm_model="another-model",
        llm_api_key="test-key",
        llm_base_url="https://llm.example.test/v1",
    )

    client = LlmClient.from_settings(settings)

    assert client.model == "another-model"
    assert created == {"api_key": "test-key", "base_url": "https://llm.example.test/v1"}


def test_cost_prices_fresh_input_cached_input_and_output_tokens_per_million() -> None:
    usage = Usage(
        model="gpt-6-luna",
        input_tokens=1_000_000,
        cached_input_tokens=400_000,
        output_tokens=200_000,
    )

    assert cost_in_dollars(usage) == pytest.approx(0.06 + 0.004 + 0.10)


def test_cost_of_a_model_without_a_known_price_is_unknown() -> None:
    usage = Usage(model="another-model", input_tokens=10, cached_input_tokens=0, output_tokens=5)

    assert cost_in_dollars(usage) is None

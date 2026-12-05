from dataclasses import dataclass
from typing import Self

from openai import OpenAI

from enovaia.config import Settings
from enovaia.generation.answer import ModelAnswer


class GenerationError(Exception):
    pass


@dataclass(frozen=True)
class Usage:
    model: str
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int


class LlmClient:
    def __init__(self, client: OpenAI, model: str) -> None:
        self._client = client
        self.model = model

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        api_key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
        return cls(OpenAI(api_key=api_key, base_url=settings.llm_base_url), settings.llm_model)

    def generate(self, instructions: str, user_input: str) -> tuple[ModelAnswer, Usage]:
        response = self._client.responses.parse(
            model=self.model,
            instructions=instructions,
            input=user_input,
            text_format=ModelAnswer,
            store=False,
        )
        if response.output_parsed is None:
            raise GenerationError(f"no structured answer (status {response.status})")
        usage = response.usage
        return response.output_parsed, Usage(
            model=response.model,
            input_tokens=usage.input_tokens,
            cached_input_tokens=usage.input_tokens_details.cached_tokens,
            output_tokens=usage.output_tokens,
        )

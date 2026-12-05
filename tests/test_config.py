import pytest

from enovaia.config import Settings

DATABASE_URL = "postgresql://user:secret@localhost:5432/db"


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in ("LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)


def test_llm_defaults_to_the_chosen_model_without_custom_address() -> None:
    settings = Settings(_env_file=None)

    assert settings.llm_model == "gpt-6-luna"
    assert settings.llm_api_key is None
    assert settings.llm_base_url is None


def test_llm_model_key_and_address_come_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_MODEL", "another-model")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example.test/v1")

    settings = Settings(_env_file=None)

    assert settings.llm_model == "another-model"
    assert settings.llm_api_key is not None
    assert settings.llm_api_key.get_secret_value() == "test-key"
    assert settings.llm_base_url == "https://llm.example.test/v1"


def test_empty_llm_variables_fall_back_to_the_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in ("LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.setenv(variable, "")

    settings = Settings(_env_file=None)

    assert settings.llm_model == "gpt-6-luna"
    assert settings.llm_api_key is None
    assert settings.llm_base_url is None


def test_llm_key_is_hidden_when_settings_are_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "test-key")

    assert "test-key" not in repr(Settings(_env_file=None))

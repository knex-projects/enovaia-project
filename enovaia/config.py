from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    database_url: str
    workbook_path: Path = Path("data/enovaia-500-casos.xlsx")
    split_path: Path = Path("data/split.json")
    llm_model: str = "gpt-6-luna"
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()

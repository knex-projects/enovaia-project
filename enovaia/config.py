from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    workbook_path: Path = Path("data/enovaia-500-casos.xlsx")
    split_path: Path = Path("data/split.json")


@lru_cache
def get_settings() -> Settings:
    return Settings()

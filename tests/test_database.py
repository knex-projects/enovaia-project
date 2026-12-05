import psycopg

from enovaia.config import get_settings


def test_database_accepts_connections():
    with psycopg.connect(get_settings().database_url) as connection:
        result = connection.execute("SELECT 1").fetchone()

    assert result == (1,)

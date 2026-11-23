"""Teste de fumaça: o banco sobe e o pgvector funciona."""

from sqlalchemy import create_engine, text

from pipeline.config import get_settings


def test_banco_tem_a_extensao_vector():
    engine = create_engine(get_settings().database_url)
    try:
        with engine.connect() as conexao:
            versao = conexao.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            ).scalar()
            distancia = conexao.execute(
                text("SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector")
            ).scalar()
    finally:
        engine.dispose()

    assert versao is not None, "A extensão vector não está ativa no banco"
    assert distancia == 1.0

"""Ambiente do Alembic. A URL vem de sqlalchemy.url (testes) ou de DOSEGUIA_DATABASE_URL."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context

from doseguia import modelos  # noqa: F401  (registra as tabelas)
from doseguia.config import obter_configuracao
from doseguia.db import Base, criar_engine

config = context.config
if config.config_file_name is not None and config.attributes.get("configurar_logs", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _url() -> str:
    return config.get_main_option("sqlalchemy.url") or obter_configuracao().database_url


def executar_online() -> None:
    engine = criar_engine(_url())
    with engine.connect() as conexao:
        context.configure(connection=conexao, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


executar_online()

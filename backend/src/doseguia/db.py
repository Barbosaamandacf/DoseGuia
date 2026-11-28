"""Engine, sessão e base declarativa do SQLAlchemy."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from doseguia.config import obter_configuracao


class Base(DeclarativeBase):
    pass


def criar_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True)


@lru_cache
def _fabrica() -> sessionmaker[Session]:
    return sessionmaker(criar_engine(obter_configuracao().database_url), expire_on_commit=False)


def nova_sessao() -> Session:
    return _fabrica()()


def obter_sessao() -> Iterator[Session]:
    """Dependência do FastAPI: uma sessão por requisição."""
    with nova_sessao() as sessao:
        yield sessao

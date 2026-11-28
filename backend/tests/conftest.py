"""Fixtures. Os testes de integração rodam contra um PostgreSQL de verdade (banco doseguia_teste),
nunca contra SQLite: as regras de integridade (CHECK, ON CONFLICT, SKIP LOCKED) são do Postgres."""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

URL_TESTE = os.environ.get(
    "DOSEGUIA_TEST_DATABASE_URL",
    "postgresql+psycopg://doseguia:doseguia_dev@127.0.0.1:5432/doseguia_teste",
)
# Precisa vir antes de importar a aplicação: a configuração é lida uma única vez.
os.environ["DOSEGUIA_DATABASE_URL"] = URL_TESTE
os.environ["DOSEGUIA_TELEGRAM_BOT_USERNAME"] = "doseguia_teste_bot"
os.environ["DOSEGUIA_GEMINI_API_KEY"] = ""

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from doseguia.api.comum import agora as relogio  # noqa: E402
from doseguia.db import nova_sessao  # noqa: E402
from doseguia.main import app  # noqa: E402
from doseguia.modelos import Usuario  # noqa: E402
from doseguia.seguranca import gerar_hash  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
SENHA = "senha-de-teste-123"
# Segunda-feira, 23/11/2026, 12:00 em São Paulo (15:00 UTC)
AGORA_PADRAO = datetime(2026, 11, 23, 15, 0, tzinfo=UTC)


@pytest.fixture(scope="session", autouse=True)
def _esquema() -> None:
    """Aplica as migrações reais (as mesmas de produção) no banco de teste."""
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.set_main_option("sqlalchemy.url", URL_TESTE)
    cfg.attributes["configurar_logs"] = False
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def _limpar() -> Iterator[None]:
    yield
    with nova_sessao() as s:
        s.execute(
            text(
                "TRUNCATE administracoes, horarios, medicamentos, pacientes, sessoes, usuarios "
                "RESTART IDENTITY CASCADE"
            )
        )
        s.commit()


@pytest.fixture
def sessao() -> Iterator[Session]:
    with nova_sessao() as s:
        yield s


class Relogio:
    def __init__(self) -> None:
        self.agora = AGORA_PADRAO

    def __call__(self) -> datetime:
        return self.agora


@pytest.fixture
def relogio_fixo() -> Iterator[Relogio]:
    r = Relogio()
    app.dependency_overrides[relogio] = r
    yield r
    app.dependency_overrides.pop(relogio, None)


def criar_usuario(email: str) -> int:
    with nova_sessao() as s:
        u = Usuario(nome=email.split("@")[0], email=email, senha_hash=gerar_hash(SENHA))
        s.add(u)
        s.commit()
        return u.id


def cliente_logado(email: str) -> TestClient:
    criar_usuario(email)
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": email, "senha": SENHA})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def cliente(relogio_fixo) -> TestClient:
    return cliente_logado("ana@teste.dev")


def novo_paciente(c: TestClient, nome: str = "Paciente Teste") -> dict:
    r = c.post("/api/pacientes", json={"nome": nome})
    assert r.status_code == 201, r.text
    return r.json()


def novo_medicamento(c: TestClient, paciente_id: int, **extra) -> dict:
    dados = {
        "nome": "Losartana",
        "dosagem": "50 mg",
        "quantidade_por_dose": "1",
        "unidade": "comprimido",
        "horarios": ["08:00", "20:00"],
        "dias_semana": [0, 1, 2, 3, 4, 5, 6],
        "data_inicio": "2026-11-01",
        "uso_continuo": True,
    } | extra
    r = c.post(f"/api/pacientes/{paciente_id}/medicamentos", json=dados)
    assert r.status_code == 201, r.text
    return r.json()

"""Configuração lida de variáveis de ambiente com prefixo DOSEGUIA_ (ou do arquivo .env)."""

from __future__ import annotations

from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracao(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DOSEGUIA_", env_file=("../.env", ".env"), extra="ignore"
    )

    database_url: str = "postgresql+psycopg://doseguia:doseguia_dev@127.0.0.1:5432/doseguia"
    fuso: str = "America/Sao_Paulo"
    telegram_token: str = ""
    telegram_bot_username: str = ""
    gemini_api_key: str = ""
    gemini_modelo: str = "gemini-2.5-flash"
    diretorio_estatico: str = ""
    seed_email: str = ""
    seed_senha: str = ""
    # Cookie "Secure" exige HTTPS. Localmente fica desligado; em produção, ligar.
    cookie_seguro: bool = False
    sessao_horas: int = 12
    # Minutos sem resposta até a dose virar "atrasada" e o lembrete ser reenviado.
    tolerancia_minutos: int = 30

    @property
    def zona(self) -> ZoneInfo:
        return ZoneInfo(self.fuso)


@lru_cache
def obter_configuracao() -> Configuracao:
    return Configuracao()

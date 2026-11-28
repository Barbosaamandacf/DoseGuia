"""Senhas e sessões.

- Senha: Argon2id (argon2-cffi), o algoritmo recomendado pela OWASP para hash de senha.
- Sessão: token aleatório em cookie HttpOnly e SameSite=Strict. O banco guarda só o SHA-256 do
  token, então um vazamento do banco não entrega sessões válidas.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from doseguia.config import obter_configuracao
from doseguia.db import obter_sessao
from doseguia.modelos import Sessao, Usuario

COOKIE_SESSAO = "doseguia_sessao"
_hasher = PasswordHasher()
# Hash fixo usado quando o e-mail não existe, para o tempo de resposta não revelar quem tem conta.
_HASH_FALSO = _hasher.hash("senha-que-nao-existe")


def gerar_hash(senha: str) -> str:
    return _hasher.hash(senha)


def senha_confere(senha_hash: str, senha: str) -> bool:
    try:
        return _hasher.verify(senha_hash, senha)
    except (VerificationError, InvalidHashError):
        return False


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def autenticar(sessao: Session, email: str, senha: str) -> Usuario | None:
    usuario = sessao.scalars(select(Usuario).where(Usuario.email == email.lower())).one_or_none()
    if usuario is None:
        senha_confere(_HASH_FALSO, senha)
        return None
    return usuario if senha_confere(usuario.senha_hash, senha) else None


def abrir_sessao(sessao: Session, usuario: Usuario) -> str:
    token = secrets.token_urlsafe(32)
    agora = datetime.now(UTC)
    sessao.execute(delete(Sessao).where(Sessao.expira_em < agora))  # limpeza oportunista
    sessao.add(
        Sessao(
            usuario_id=usuario.id,
            token_hash=_hash_token(token),
            expira_em=agora + timedelta(hours=obter_configuracao().sessao_horas),
        )
    )
    sessao.commit()
    return token


def encerrar_sessao(sessao: Session, token: str) -> None:
    sessao.execute(delete(Sessao).where(Sessao.token_hash == _hash_token(token)))
    sessao.commit()


def usuario_atual(
    doseguia_sessao: str | None = Cookie(default=None),
    sessao: Session = Depends(obter_sessao),
) -> Usuario:
    """Dependência das rotas protegidas: 401 se não houver sessão válida."""
    nao_autorizado = HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")
    if not doseguia_sessao:
        raise nao_autorizado
    registro = sessao.scalars(
        select(Sessao).where(
            Sessao.token_hash == _hash_token(doseguia_sessao),
            Sessao.expira_em > datetime.now(UTC),
        )
    ).one_or_none()
    if registro is None:
        raise nao_autorizado
    usuario = sessao.get(Usuario, registro.usuario_id)
    if usuario is None:
        raise nao_autorizado
    return usuario

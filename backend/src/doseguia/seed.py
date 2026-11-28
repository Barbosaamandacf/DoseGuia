"""Dados de demonstração, todos fictícios. Idempotente: se a conta já existe, não faz nada.

Uso: python -m doseguia.seed   (lê DOSEGUIA_SEED_EMAIL e DOSEGUIA_SEED_SENHA)
"""

from __future__ import annotations

import secrets
import sys
from datetime import date, time, timedelta
from decimal import Decimal

from sqlalchemy import select

from doseguia.config import obter_configuracao
from doseguia.db import nova_sessao
from doseguia.modelos import Horario, Medicamento, Paciente, Usuario
from doseguia.seguranca import gerar_hash

TODOS_OS_DIAS = [0, 1, 2, 3, 4, 5, 6]


def _med(nome, dosagem, qtd, unidade, horarios, **extra) -> Medicamento:
    return Medicamento(
        nome=nome,
        dosagem=dosagem,
        quantidade_por_dose=Decimal(qtd),
        unidade=unidade,
        horarios=[Horario(hora=time.fromisoformat(h)) for h in horarios],
        dias_semana=extra.pop("dias_semana", TODOS_OS_DIAS),
        **extra,
    )


def popular() -> None:
    cfg = obter_configuracao()
    email, senha = cfg.seed_email.strip().lower(), cfg.seed_senha
    if not email or len(senha) < 8:
        print("Defina DOSEGUIA_SEED_EMAIL e DOSEGUIA_SEED_SENHA (8+ caracteres).", file=sys.stderr)
        sys.exit(1)

    hoje = date.today()  # noqa: DTZ011  (dado de demonstração)
    with nova_sessao() as s:
        if s.scalars(select(Usuario).where(Usuario.email == email)).first():
            print("Seed: conta já existe, nada a fazer.")
            return
        cuidadora = Usuario(nome="Cuidadora Demo", email=email, senha_hash=gerar_hash(senha))
        s.add(cuidadora)
        s.flush()

        maria = Paciente(
            cuidador_id=cuidadora.id,
            nome="Maria Aparecida (fictícia)",
            data_nascimento=date(1946, 3, 12),
            observacoes="Prefere tomar os remédios com água morna.",
            codigo_vinculo=secrets.token_hex(4),
        )
        maria.medicamentos = [
            _med(
                "Losartana",
                "50 mg",
                "1",
                "comprimido",
                ["08:00", "20:00"],
                data_inicio=hoje - timedelta(days=120),
                uso_continuo=True,
            ),
            _med(
                "Metformina",
                "850 mg",
                "1",
                "comprimido",
                ["12:30"],
                data_inicio=hoje - timedelta(days=60),
                uso_continuo=True,
                observacoes="Tomar após o almoço.",
            ),
            _med(
                "Amoxicilina",
                "500 mg",
                "1",
                "cápsula",
                ["07:00", "15:00", "23:00"],
                data_inicio=hoje - timedelta(days=3),
                data_fim=hoje + timedelta(days=4),
            ),
            _med(
                "Vitamina D",
                "7.000 UI",
                "1",
                "cápsula",
                ["09:00"],
                dias_semana=[6],
                data_inicio=hoje - timedelta(days=30),
                uso_continuo=True,
            ),
            _med(
                "Dipirona",
                "500 mg/ml",
                "20",
                "gota",
                ["10:00"],
                data_inicio=hoje - timedelta(days=20),
                data_fim=hoje - timedelta(days=15),
            ),
        ]
        jose = Paciente(
            cuidador_id=cuidadora.id,
            nome="José Carlos (fictício)",
            data_nascimento=date(1939, 11, 2),
            codigo_vinculo=secrets.token_hex(4),
        )
        jose.medicamentos = [
            _med(
                "Levotiroxina",
                "75 mcg",
                "1",
                "comprimido",
                ["06:30"],
                data_inicio=hoje - timedelta(days=200),
                uso_continuo=True,
                dias_semana=[0, 1, 2, 3, 4],
                observacoes="Em jejum, 30 min antes do café.",
            ),
            _med(
                "Sinvastatina",
                "20 mg",
                "1",
                "comprimido",
                ["21:00"],
                data_inicio=hoje - timedelta(days=90),
                uso_continuo=True,
            ),
        ]
        s.add_all([maria, jose])
        s.commit()
        print(f"Seed: conta {email} criada com 2 pacientes fictícios.")


if __name__ == "__main__":
    popular()

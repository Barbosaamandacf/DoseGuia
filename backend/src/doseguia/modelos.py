"""Tabelas. As regras de integridade mais importantes estão no banco (CHECK, UNIQUE, FK), e não só
na API: mesmo um script que escreva direto no banco não consegue gravar um tratamento inválido."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from doseguia.db import Base

STATUS_DOSE = ("pendente", "tomado", "pulado", "atrasado")
ORIGEM_REGISTRO = ("bot", "web")


class Usuario(Base):
    """Cuidador ou cuidadora: dono dos cadastros de pacientes."""

    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    senha_hash: Mapped[str] = mapped_column(String(255))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Sessao(Base):
    """Sessão de login. Guarda só o hash do token: quem lê o banco não consegue se passar pelo
    usuário."""

    __tablename__ = "sessoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Paciente(Base):
    __tablename__ = "pacientes"

    id: Mapped[int] = mapped_column(primary_key=True)
    cuidador_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="RESTRICT"))
    nome: Mapped[str] = mapped_column(String(120))
    data_nascimento: Mapped[date | None] = mapped_column(Date)
    observacoes: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Chat do Telegram que recebe os lembretes deste paciente (em geral, o do cuidador).
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger)
    # Código que o cuidador envia ao bot (/start <código>) para vincular o chat.
    codigo_vinculo: Mapped[str] = mapped_column(String(16), unique=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    medicamentos: Mapped[list[Medicamento]] = relationship(
        back_populates="paciente", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (Index("ix_pacientes_cuidador", "cuidador_id"),)


class Medicamento(Base):
    __tablename__ = "medicamentos"

    id: Mapped[int] = mapped_column(primary_key=True)
    paciente_id: Mapped[int] = mapped_column(ForeignKey("pacientes.id", ondelete="CASCADE"))
    nome: Mapped[str] = mapped_column(String(120))
    dosagem: Mapped[str] = mapped_column(String(60))  # como está na receita, ex.: "500 mg"
    quantidade_por_dose: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    unidade: Mapped[str] = mapped_column(String(30))  # comprimido, ml, gota...
    # 0 = segunda ... 6 = domingo (date.weekday())
    dias_semana: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    data_inicio: Mapped[date] = mapped_column(Date)
    data_fim: Mapped[date | None] = mapped_column(Date)
    uso_continuo: Mapped[bool] = mapped_column(Boolean, default=False)
    observacoes: Mapped[str] = mapped_column(Text, default="", server_default="")
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    paciente: Mapped[Paciente] = relationship(back_populates="medicamentos")
    horarios: Mapped[list[Horario]] = relationship(
        back_populates="medicamento",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Horario.hora",
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint("quantidade_por_dose > 0", name="ck_medicamentos_quantidade_positiva"),
        CheckConstraint(
            "cardinality(dias_semana) > 0 AND dias_semana <@ ARRAY[0,1,2,3,4,5,6]::smallint[]",
            name="ck_medicamentos_dias_validos",
        ),
        CheckConstraint(
            "data_fim IS NULL OR data_fim >= data_inicio", name="ck_medicamentos_periodo"
        ),
        # Uso contínuo não tem data de término.
        CheckConstraint(
            "NOT uso_continuo OR data_fim IS NULL", name="ck_medicamentos_continuo_sem_fim"
        ),
        Index("ix_medicamentos_paciente", "paciente_id"),
    )


class Horario(Base):
    __tablename__ = "horarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    medicamento_id: Mapped[int] = mapped_column(ForeignKey("medicamentos.id", ondelete="CASCADE"))
    hora: Mapped[time] = mapped_column(Time)

    medicamento: Mapped[Medicamento] = relationship(back_populates="horarios")

    __table_args__ = (UniqueConstraint("medicamento_id", "hora", name="uq_horarios_med_hora"),)


class Administracao(Base):
    """Uma dose prevista e o que aconteceu com ela."""

    __tablename__ = "administracoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    medicamento_id: Mapped[int] = mapped_column(ForeignKey("medicamentos.id", ondelete="CASCADE"))
    previsto_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(10), default="pendente", server_default="pendente")
    registrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    origem: Mapped[str | None] = mapped_column(String(5))
    alertado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reenviado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    medicamento: Mapped[Medicamento] = relationship()

    __table_args__ = (
        # Idempotência do worker: a mesma dose nunca é criada (nem avisada) duas vezes.
        UniqueConstraint("medicamento_id", "previsto_em", name="uq_administracoes_dose"),
        CheckConstraint(
            "status IN ('pendente','tomado','pulado','atrasado')",
            name="ck_administracoes_status",
        ),
        CheckConstraint(
            "origem IS NULL OR origem IN ('bot','web')", name="ck_administracoes_origem"
        ),
        # Tomado ou pulado sempre tem quando e por onde foi registrado.
        CheckConstraint(
            "status NOT IN ('tomado','pulado')"
            " OR (registrado_em IS NOT NULL AND origem IS NOT NULL)",
            name="ck_administracoes_registro",
        ),
        Index("ix_administracoes_previsto", "previsto_em"),
    )

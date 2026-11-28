"""Contratos de entrada e saída da API (Pydantic). A validação aqui dá mensagens claras para a
tela; o banco repete as regras críticas com CHECK constraints."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Situacao = Literal["ativo", "a_iniciar", "encerrado", "suspenso"]
StatusDose = Literal["pendente", "tomado", "pulado", "atrasado"]


class Login(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    senha: str = Field(min_length=1, max_length=200)


class UsuarioSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nome: str
    email: str


class PacienteEntrada(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    data_nascimento: date | None = None
    observacoes: str = Field(default="", max_length=2000)

    @field_validator("nome")
    @classmethod
    def _limpar(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Informe o nome do paciente.")
        return v

    @field_validator("data_nascimento")
    @classmethod
    def _nascimento(cls, v: date | None) -> date | None:
        if v is not None and (v > date.today() or v.year < 1900):  # noqa: DTZ011
            raise ValueError("Data de nascimento inválida.")
        return v


class PacienteSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nome: str
    data_nascimento: date | None
    observacoes: str
    ativo: bool
    telegram_vinculado: bool
    codigo_vinculo: str
    link_telegram: str | None
    medicamentos_ativos: int


class MedicamentoEntrada(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    dosagem: str = Field(min_length=1, max_length=60, examples=["500 mg"])
    quantidade_por_dose: Decimal = Field(gt=0, le=1000, decimal_places=2)
    unidade: str = Field(min_length=1, max_length=30, examples=["comprimido"])
    horarios: list[time] = Field(min_length=1, max_length=12)
    dias_semana: list[int] = Field(min_length=1, max_length=7)
    data_inicio: date
    data_fim: date | None = None
    uso_continuo: bool = False
    observacoes: str = Field(default="", max_length=2000)

    @field_validator("nome", "dosagem", "unidade")
    @classmethod
    def _limpar(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Campo obrigatório.")
        return v

    @field_validator("horarios")
    @classmethod
    def _horarios(cls, v: list[time]) -> list[time]:
        normalizados = sorted({h.replace(second=0, microsecond=0, tzinfo=None) for h in v})
        if len(normalizados) != len(v):
            raise ValueError("Há horários repetidos.")
        return normalizados

    @field_validator("dias_semana")
    @classmethod
    def _dias(cls, v: list[int]) -> list[int]:
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("Dias da semana vão de 0 (segunda) a 6 (domingo).")
        return sorted(set(v))

    @model_validator(mode="after")
    def _periodo(self) -> MedicamentoEntrada:
        if self.uso_continuo and self.data_fim is not None:
            raise ValueError("Medicamento de uso contínuo não tem data de término.")
        if self.data_fim is not None and self.data_fim < self.data_inicio:
            raise ValueError("A data de término não pode ser antes da data de início.")
        return self


class MedicamentoSaida(BaseModel):
    id: int
    paciente_id: int
    nome: str
    dosagem: str
    quantidade_por_dose: Decimal
    unidade: str
    horarios: list[time]
    dias_semana: list[int]
    data_inicio: date
    data_fim: date | None
    uso_continuo: bool
    observacoes: str
    ativo: bool
    situacao: Situacao


class DoseSaida(BaseModel):
    id: int
    previsto_em: datetime
    status: StatusDose
    registrado_em: datetime | None
    origem: str | None
    paciente_id: int
    paciente: str
    medicamento_id: int
    medicamento: str
    dosagem: str
    quantidade: str
    observacoes: str


class RegistroDose(BaseModel):
    status: Literal["tomado", "pulado"]


class AdesaoSaida(BaseModel):
    previstas: int
    tomadas: int
    puladas: int
    sem_registro: int
    percentual: float | None


class AdesaoMedicamento(AdesaoSaida):
    medicamento_id: int
    medicamento: str


class AdesaoPaciente(AdesaoSaida):
    paciente_id: int
    paciente: str
    medicamentos: list[AdesaoMedicamento]


class AdesaoDia(BaseModel):
    dia: date
    previstas: int
    tomadas: int


class PainelSaida(BaseModel):
    dias: int
    geral: AdesaoSaida
    pacientes: list[AdesaoPaciente]
    por_dia: list[AdesaoDia]


class ReceitaItem(BaseModel):
    """Sugestão extraída de uma foto de receita. Sempre revisada pelo cuidador antes de salvar."""

    nome: str
    dosagem: str
    quantidade_por_dose: Decimal | None
    unidade: str
    horarios: list[time]
    dias_semana: list[int]
    duracao_dias: int | None
    uso_continuo: bool
    observacoes: str


class ReceitaSaida(BaseModel):
    itens: list[ReceitaItem]
    aviso: str

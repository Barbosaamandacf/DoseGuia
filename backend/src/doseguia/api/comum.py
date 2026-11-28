"""Peças compartilhadas pelas rotas: relógio injetável e montagem das respostas."""

from __future__ import annotations

from datetime import UTC, date, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from doseguia.api.esquemas import DoseSaida, MedicamentoSaida, PacienteSaida
from doseguia.config import obter_configuracao
from doseguia.modelos import Administracao, Medicamento, Paciente, Usuario
from doseguia.servicos.doses import quantidade_legivel


def agora() -> datetime:
    """Relógio da API. Os testes substituem esta dependência para controlar o tempo."""
    return datetime.now(UTC)


def hoje_local(instante: datetime) -> date:
    return instante.astimezone(obter_configuracao().zona).date()


def paciente_do_cuidador(sessao: Session, paciente_id: int, usuario: Usuario) -> Paciente:
    """Busca o paciente garantindo que ele pertence ao cuidador logado (senão 404)."""
    paciente = sessao.get(Paciente, paciente_id)
    if paciente is None or paciente.cuidador_id != usuario.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Paciente não encontrado.")
    return paciente


def medicamento_do_cuidador(sessao: Session, medicamento_id: int, usuario: Usuario) -> Medicamento:
    med = sessao.get(Medicamento, medicamento_id)
    if med is None or med.paciente.cuidador_id != usuario.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicamento não encontrado.")
    return med


def situacao(m: Medicamento, hoje: date) -> str:
    if not m.ativo:
        return "suspenso"
    if m.data_fim is not None and m.data_fim < hoje:
        return "encerrado"
    if m.data_inicio > hoje:
        return "a_iniciar"
    return "ativo"


def saida_medicamento(m: Medicamento, hoje: date) -> MedicamentoSaida:
    return MedicamentoSaida(
        id=m.id,
        paciente_id=m.paciente_id,
        nome=m.nome,
        dosagem=m.dosagem,
        quantidade_por_dose=m.quantidade_por_dose,
        unidade=m.unidade,
        horarios=[h.hora for h in m.horarios],
        dias_semana=list(m.dias_semana),
        data_inicio=m.data_inicio,
        data_fim=m.data_fim,
        uso_continuo=m.uso_continuo,
        observacoes=m.observacoes,
        ativo=m.ativo,
        situacao=situacao(m, hoje),
    )


def saida_paciente(p: Paciente, hoje: date) -> PacienteSaida:
    bot = obter_configuracao().telegram_bot_username
    return PacienteSaida(
        id=p.id,
        nome=p.nome,
        data_nascimento=p.data_nascimento,
        observacoes=p.observacoes,
        ativo=p.ativo,
        telegram_vinculado=p.telegram_chat_id is not None,
        codigo_vinculo=p.codigo_vinculo,
        link_telegram=f"https://t.me/{bot}?start={p.codigo_vinculo}" if bot else None,
        medicamentos_ativos=sum(1 for m in p.medicamentos if situacao(m, hoje) == "ativo"),
    )


def saida_dose(adm: Administracao) -> DoseSaida:
    m = adm.medicamento
    return DoseSaida(
        id=adm.id,
        previsto_em=adm.previsto_em,
        status=adm.status,  # type: ignore[arg-type]
        registrado_em=adm.registrado_em,
        origem=adm.origem,
        paciente_id=m.paciente_id,
        paciente=m.paciente.nome,
        medicamento_id=m.id,
        medicamento=m.nome,
        dosagem=m.dosagem,
        quantidade=quantidade_legivel(m),
        observacoes=m.observacoes,
    )


def tem_historico(sessao: Session, *condicoes) -> bool:
    """Existe dose registrada (tomada ou pulada) que impede apagar o cadastro?"""
    total = sessao.scalar(
        select(func.count())
        .select_from(Administracao)
        .join(Medicamento)
        .where(Administracao.status.in_(("tomado", "pulado")), *condicoes)
    )
    return bool(total)

"""Doses no banco: gerar (materializar), avisar, marcar atraso e registrar.

O motor puro (dominio/agenda.py) diz QUANDO cada dose acontece. Este módulo grava essas doses na
tabela ``administracoes`` e controla o ciclo de vida delas:

    pendente ──(cuidador registra)──> tomado | pulado
    pendente ──(passou a tolerância)─> atrasado ──(cuidador registra)──> tomado | pulado

Idempotência: a inserção usa ``ON CONFLICT DO NOTHING`` sobre (medicamento_id, previsto_em), então
rodar o worker duas vezes, ou a API e o worker ao mesmo tempo, nunca duplica uma dose.
Concorrência entre workers: os alertas são reservados com ``FOR UPDATE SKIP LOCKED``, então cada
dose é avisada por um único processo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from doseguia.dominio.agenda import Prescricao, doses_previstas, janela_do_dia
from doseguia.modelos import Administracao, Medicamento, Paciente

# Quanto antes do horário o cuidador pode registrar uma dose (ex.: deu o remédio no café).
ANTECEDENCIA_MAXIMA = timedelta(hours=2)


class DoseNaoEncontrada(Exception):
    pass


class RegistroInvalido(Exception):
    pass


def prescricao_de(m: Medicamento) -> Prescricao:
    return Prescricao(
        medicamento_id=m.id,
        horarios=tuple(h.hora for h in m.horarios),
        dias_semana=frozenset(m.dias_semana),
        data_inicio=m.data_inicio,
        data_fim=m.data_fim,
    )


def materializar(
    sessao: Session,
    inicio: datetime,
    fim: datetime,
    fuso: ZoneInfo,
    cuidador_id: int | None = None,
) -> int:
    """Grava como 'pendente' as doses previstas em [inicio, fim) que ainda não existem.

    Devolve quantas doses novas foram criadas. Não faz commit.
    """
    consulta = select(Medicamento).join(Paciente).where(Medicamento.ativo, Paciente.ativo)
    if cuidador_id is not None:
        consulta = consulta.where(Paciente.cuidador_id == cuidador_id)
    prescricoes = [prescricao_de(m) for m in sessao.scalars(consulta)]
    doses = doses_previstas(prescricoes, inicio, fim, fuso)
    if not doses:
        return 0
    resultado = sessao.execute(
        insert(Administracao)
        .values([{"medicamento_id": d.medicamento_id, "previsto_em": d.previsto_em} for d in doses])
        .on_conflict_do_nothing(constraint="uq_administracoes_dose")
        .returning(Administracao.id)
    )
    return len(resultado.all())


def materializar_dia(
    sessao: Session, dia: date, fuso: ZoneInfo, cuidador_id: int | None = None
) -> int:
    inicio, fim = janela_do_dia(dia, fuso)
    return materializar(sessao, inicio, fim, fuso, cuidador_id)


def descartar_doses_futuras(sessao: Session, medicamento_id: int, agora: datetime) -> None:
    """Ao editar ou desativar um medicamento, apaga as doses futuras ainda não respondidas.

    As próximas chamadas de ``materializar`` recriam o que continuar valendo. O histórico (doses
    passadas ou já registradas) nunca é apagado. Não faz commit.
    """
    sessao.execute(
        delete(Administracao).where(
            Administracao.medicamento_id == medicamento_id,
            Administracao.previsto_em > agora,
            Administracao.status == "pendente",
        )
    )


@dataclass(frozen=True)
class Alerta:
    administracao_id: int
    chat_id: int
    paciente: str
    medicamento: str
    dosagem: str
    quantidade: str
    previsto_em: datetime
    observacoes: str
    reenvio: bool


def quantidade_legivel(m: Medicamento) -> str:
    q = m.quantidade_por_dose.normalize()
    return f"{q:f}".replace(".", ",") + f" {m.unidade}"


def _alerta(adm: Administracao, reenvio: bool) -> Alerta:
    m = adm.medicamento
    return Alerta(
        administracao_id=adm.id,
        chat_id=m.paciente.telegram_chat_id or 0,
        paciente=m.paciente.nome,
        medicamento=m.nome,
        dosagem=m.dosagem,
        quantidade=quantidade_legivel(m),
        previsto_em=adm.previsto_em,
        observacoes=m.observacoes,
        reenvio=reenvio,
    )


def ciclo_de_alertas(
    sessao: Session, agora: datetime, fuso: ZoneInfo, tolerancia: timedelta
) -> list[Alerta]:
    """Um ciclo do worker (roda a cada minuto). Faz commit.

    1. Garante as doses de hoje e de amanhã no banco.
    2. Reserva as doses que chegaram no horário e ainda não foram avisadas.
    3. Marca como 'atrasado' o que passou da tolerância sem resposta e agenda um único reenvio.

    Devolve os alertas a enviar. Doses de pacientes sem Telegram vinculado são marcadas como
    avisadas sem envio (a tela "Hoje" continua mostrando).
    """
    hoje = agora.astimezone(fuso).date()
    materializar_dia(sessao, hoje, fuso)
    materializar_dia(sessao, hoje + timedelta(days=1), fuso)

    alertas: list[Alerta] = []

    devidas = sessao.scalars(
        select(Administracao)
        .where(
            Administracao.status == "pendente",
            Administracao.alertado_em.is_(None),
            Administracao.previsto_em <= agora,
            # Não avisa dose antiga (ex.: o worker ficou desligado por horas).
            Administracao.previsto_em > agora - tolerancia,
        )
        .order_by(Administracao.previsto_em)
        .with_for_update(skip_locked=True)
    ).all()
    for adm in devidas:
        adm.alertado_em = agora
        if adm.medicamento.paciente.telegram_chat_id:
            alertas.append(_alerta(adm, reenvio=False))

    atrasadas = sessao.scalars(
        select(Administracao)
        .where(
            Administracao.status == "pendente",
            Administracao.previsto_em <= agora - tolerancia,
        )
        .with_for_update(skip_locked=True)
    ).all()
    for adm in atrasadas:
        adm.status = "atrasado"
        # Reenvia uma única vez, e só se o atraso é recente (não acumula lembretes antigos).
        recente = adm.previsto_em > agora - 2 * tolerancia
        if adm.reenviado_em is None and recente:
            adm.reenviado_em = agora
            if adm.medicamento.paciente.telegram_chat_id:
                alertas.append(_alerta(adm, reenvio=True))

    sessao.commit()
    return alertas


def liberar_alerta(sessao: Session, alerta: Alerta) -> None:
    """Desfaz a reserva quando o envio falhou, para tentar de novo no próximo ciclo."""
    valores = {"reenviado_em": None} if alerta.reenvio else {"alertado_em": None}
    sessao.execute(
        update(Administracao).where(Administracao.id == alerta.administracao_id).values(**valores)
    )
    sessao.commit()


def registrar(
    sessao: Session,
    administracao_id: int,
    status: str,
    origem: str,
    agora: datetime,
    *,
    cuidador_id: int | None = None,
    chat_id: int | None = None,
) -> Administracao:
    """Registra 'tomado' ou 'pulado'. Faz commit.

    Exige que a dose pertença a quem registra: o cuidador logado (web) ou o chat do Telegram
    vinculado ao paciente (bot). Dose de outra pessoa responde como "não encontrada", para não
    revelar que ela existe.
    """
    if status not in ("tomado", "pulado"):
        raise RegistroInvalido("Status deve ser 'tomado' ou 'pulado'.")
    if cuidador_id is None and chat_id is None:
        raise RegistroInvalido("Registro sem dono identificado.")
    consulta = (
        select(Administracao)
        .join(Medicamento)
        .join(Paciente)
        .where(Administracao.id == administracao_id)
        .with_for_update(of=Administracao)
    )
    if cuidador_id is not None:
        consulta = consulta.where(Paciente.cuidador_id == cuidador_id)
    if chat_id is not None:
        consulta = consulta.where(Paciente.telegram_chat_id == chat_id)
    adm = sessao.scalars(consulta).one_or_none()
    if adm is None:
        raise DoseNaoEncontrada
    if adm.status in ("tomado", "pulado"):
        raise RegistroInvalido(f"Esta dose já foi registrada como '{adm.status}'.")
    if adm.previsto_em > agora + ANTECEDENCIA_MAXIMA:
        raise RegistroInvalido("Só é possível registrar uma dose até 2 horas antes do horário.")
    adm.status = status
    adm.origem = origem
    adm.registrado_em = agora
    sessao.commit()
    return adm

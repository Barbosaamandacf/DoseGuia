"""Rotas da API (prefixo /api). Toda rota, exceto login, exige sessão, e todo acesso a paciente,
medicamento ou dose é filtrado pelo cuidador logado."""

from __future__ import annotations

import secrets
from collections import defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from doseguia.api import comum
from doseguia.api.comum import agora as relogio
from doseguia.api.esquemas import (
    AdesaoDia,
    AdesaoMedicamento,
    AdesaoPaciente,
    AdesaoSaida,
    DoseSaida,
    Login,
    MedicamentoEntrada,
    MedicamentoSaida,
    PacienteEntrada,
    PacienteSaida,
    PainelSaida,
    RegistroDose,
    UsuarioSaida,
)
from doseguia.config import obter_configuracao
from doseguia.db import obter_sessao
from doseguia.dominio.adesao import calcular_adesao
from doseguia.dominio.agenda import janela_do_dia
from doseguia.modelos import Administracao, Horario, Medicamento, Paciente, Usuario
from doseguia.seguranca import (
    COOKIE_SESSAO,
    abrir_sessao,
    autenticar,
    encerrar_sessao,
    usuario_atual,
)
from doseguia.servicos import doses as servico_doses

rotas = APIRouter(prefix="/api")


# --- Autenticação ---------------------------------------------------------------------------


@rotas.post("/auth/login", response_model=UsuarioSaida)
def login(dados: Login, resposta: Response, sessao: Session = Depends(obter_sessao)) -> Usuario:
    usuario = autenticar(sessao, dados.email, dados.senha)
    if usuario is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos.")
    cfg = obter_configuracao()
    resposta.set_cookie(
        COOKIE_SESSAO,
        abrir_sessao(sessao, usuario),
        max_age=cfg.sessao_horas * 3600,
        httponly=True,
        samesite="strict",
        secure=cfg.cookie_seguro,
        path="/",
    )
    return usuario


@rotas.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    resposta: Response,
    doseguia_sessao: str | None = Cookie(default=None),
    sessao: Session = Depends(obter_sessao),
) -> None:
    if doseguia_sessao:
        encerrar_sessao(sessao, doseguia_sessao)
    resposta.delete_cookie(COOKIE_SESSAO, path="/")


@rotas.get("/auth/eu", response_model=UsuarioSaida)
def eu(usuario: Usuario = Depends(usuario_atual)) -> Usuario:
    return usuario


# --- Pacientes ------------------------------------------------------------------------------


@rotas.get("/pacientes", response_model=list[PacienteSaida])
def listar_pacientes(
    incluir_inativos: bool = False,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> list[PacienteSaida]:
    consulta = select(Paciente).where(Paciente.cuidador_id == usuario.id).order_by(Paciente.nome)
    if not incluir_inativos:
        consulta = consulta.where(Paciente.ativo)
    hoje = comum.hoje_local(agora)
    return [comum.saida_paciente(p, hoje) for p in sessao.scalars(consulta)]


@rotas.post("/pacientes", response_model=PacienteSaida, status_code=status.HTTP_201_CREATED)
def criar_paciente(
    dados: PacienteEntrada,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> PacienteSaida:
    paciente = Paciente(
        cuidador_id=usuario.id, codigo_vinculo=secrets.token_hex(4), **dados.model_dump()
    )
    sessao.add(paciente)
    sessao.commit()
    return comum.saida_paciente(paciente, comum.hoje_local(agora))


@rotas.get("/pacientes/{paciente_id}", response_model=PacienteSaida)
def obter_paciente(
    paciente_id: int,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> PacienteSaida:
    paciente = comum.paciente_do_cuidador(sessao, paciente_id, usuario)
    return comum.saida_paciente(paciente, comum.hoje_local(agora))


@rotas.put("/pacientes/{paciente_id}", response_model=PacienteSaida)
def editar_paciente(
    paciente_id: int,
    dados: PacienteEntrada,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> PacienteSaida:
    paciente = comum.paciente_do_cuidador(sessao, paciente_id, usuario)
    for campo, valor in dados.model_dump().items():
        setattr(paciente, campo, valor)
    sessao.commit()
    return comum.saida_paciente(paciente, comum.hoje_local(agora))


@rotas.post("/pacientes/{paciente_id}/ativo", response_model=PacienteSaida)
def alterar_ativo_paciente(
    paciente_id: int,
    ativo: bool = Query(...),
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> PacienteSaida:
    """Desativar preserva o histórico e para os lembretes; reativar volta a gerar doses."""
    paciente = comum.paciente_do_cuidador(sessao, paciente_id, usuario)
    paciente.ativo = ativo
    if not ativo:
        for m in paciente.medicamentos:
            servico_doses.descartar_doses_futuras(sessao, m.id, agora)
    sessao.commit()
    return comum.saida_paciente(paciente, comum.hoje_local(agora))


@rotas.delete("/pacientes/{paciente_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_paciente(
    paciente_id: int,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> None:
    """Só apaga cadastro sem doses registradas. Com histórico, o caminho é desativar."""
    paciente = comum.paciente_do_cuidador(sessao, paciente_id, usuario)
    if comum.tem_historico(sessao, Medicamento.paciente_id == paciente.id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Este paciente tem doses registradas. Desative o cadastro para preservar o histórico.",
        )
    sessao.delete(paciente)
    sessao.commit()


# --- Medicamentos ---------------------------------------------------------------------------


def _aplicar(med: Medicamento, dados: MedicamentoEntrada) -> None:
    valores = dados.model_dump(exclude={"horarios"})
    for campo, valor in valores.items():
        setattr(med, campo, valor)
    atuais = {h.hora: h for h in med.horarios}
    novos = set(dados.horarios)
    med.horarios = [atuais.get(h) or Horario(hora=h) for h in sorted(novos)]


@rotas.get("/pacientes/{paciente_id}/medicamentos", response_model=list[MedicamentoSaida])
def listar_medicamentos(
    paciente_id: int,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> list[MedicamentoSaida]:
    paciente = comum.paciente_do_cuidador(sessao, paciente_id, usuario)
    hoje = comum.hoje_local(agora)
    meds = sorted(paciente.medicamentos, key=lambda m: m.nome.lower())
    return [comum.saida_medicamento(m, hoje) for m in meds]


@rotas.post(
    "/pacientes/{paciente_id}/medicamentos",
    response_model=MedicamentoSaida,
    status_code=status.HTTP_201_CREATED,
)
def criar_medicamento(
    paciente_id: int,
    dados: MedicamentoEntrada,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> MedicamentoSaida:
    paciente = comum.paciente_do_cuidador(sessao, paciente_id, usuario)
    if not paciente.ativo:
        raise HTTPException(status.HTTP_409_CONFLICT, "Reative o paciente antes de cadastrar.")
    med = Medicamento(paciente_id=paciente.id)
    _aplicar(med, dados)
    sessao.add(med)
    sessao.commit()
    return comum.saida_medicamento(med, comum.hoje_local(agora))


@rotas.get("/medicamentos/{medicamento_id}", response_model=MedicamentoSaida)
def obter_medicamento(
    medicamento_id: int,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> MedicamentoSaida:
    med = comum.medicamento_do_cuidador(sessao, medicamento_id, usuario)
    return comum.saida_medicamento(med, comum.hoje_local(agora))


@rotas.put("/medicamentos/{medicamento_id}", response_model=MedicamentoSaida)
def editar_medicamento(
    medicamento_id: int,
    dados: MedicamentoEntrada,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> MedicamentoSaida:
    """Editar refaz as doses futuras não respondidas; o histórico fica como estava."""
    med = comum.medicamento_do_cuidador(sessao, medicamento_id, usuario)
    _aplicar(med, dados)
    servico_doses.descartar_doses_futuras(sessao, med.id, agora)
    sessao.commit()
    return comum.saida_medicamento(med, comum.hoje_local(agora))


@rotas.post("/medicamentos/{medicamento_id}/ativo", response_model=MedicamentoSaida)
def alterar_ativo_medicamento(
    medicamento_id: int,
    ativo: bool = Query(...),
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> MedicamentoSaida:
    med = comum.medicamento_do_cuidador(sessao, medicamento_id, usuario)
    med.ativo = ativo
    if not ativo:
        servico_doses.descartar_doses_futuras(sessao, med.id, agora)
    sessao.commit()
    return comum.saida_medicamento(med, comum.hoje_local(agora))


@rotas.delete("/medicamentos/{medicamento_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_medicamento(
    medicamento_id: int,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> None:
    med = comum.medicamento_do_cuidador(sessao, medicamento_id, usuario)
    if comum.tem_historico(sessao, Medicamento.id == med.id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Este medicamento tem doses registradas. Suspenda em vez de excluir.",
        )
    sessao.delete(med)
    sessao.commit()


# --- Doses ----------------------------------------------------------------------------------


@rotas.get("/doses", response_model=list[DoseSaida])
def doses_do_dia(
    dia: date | None = None,
    paciente_id: int | None = None,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> list[DoseSaida]:
    """Agenda de um dia (padrão: hoje). Gera as doses do dia se o worker ainda não gerou."""
    fuso = obter_configuracao().zona
    dia = dia or comum.hoje_local(agora)
    servico_doses.materializar_dia(sessao, dia, fuso, cuidador_id=usuario.id)
    sessao.commit()
    inicio, fim = janela_do_dia(dia, fuso)
    consulta = (
        select(Administracao)
        .join(Medicamento)
        .join(Paciente)
        .where(
            Paciente.cuidador_id == usuario.id,
            Administracao.previsto_em >= inicio,
            Administracao.previsto_em < fim,
        )
        .order_by(Administracao.previsto_em, Paciente.nome, Medicamento.nome)
    )
    if paciente_id is not None:
        consulta = consulta.where(Paciente.id == paciente_id)
    return [comum.saida_dose(a) for a in sessao.scalars(consulta)]


@rotas.post("/doses/{dose_id}/registro", response_model=DoseSaida)
def registrar_dose(
    dose_id: int,
    dados: RegistroDose,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> DoseSaida:
    try:
        adm = servico_doses.registrar(
            sessao, dose_id, dados.status, "web", agora, cuidador_id=usuario.id
        )
    except servico_doses.DoseNaoEncontrada:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dose não encontrada.") from None
    except servico_doses.RegistroInvalido as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from None
    return comum.saida_dose(adm)


@rotas.get("/pacientes/{paciente_id}/historico", response_model=list[DoseSaida])
def historico(
    paciente_id: int,
    dias: int = Query(30, ge=1, le=365),
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> list[DoseSaida]:
    """Doses já vencidas ou registradas, da mais recente para a mais antiga."""
    paciente = comum.paciente_do_cuidador(sessao, paciente_id, usuario)
    consulta = (
        select(Administracao)
        .join(Medicamento)
        .where(
            Medicamento.paciente_id == paciente.id,
            Administracao.previsto_em >= agora - timedelta(days=dias),
            (Administracao.previsto_em <= agora) | Administracao.status.in_(("tomado", "pulado")),
        )
        .order_by(Administracao.previsto_em.desc())
    )
    return [comum.saida_dose(a) for a in sessao.scalars(consulta)]


# --- Painel de adesão -----------------------------------------------------------------------


@rotas.get("/painel", response_model=PainelSaida)
def painel(
    dias: int = Query(7, ge=1, le=90),
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
    agora: datetime = Depends(relogio),
) -> PainelSaida:
    """Adesão ao tratamento nos últimos ``dias`` dias (contando hoje), geral, por paciente, por
    medicamento e dia a dia. A regra do que conta está em dominio/adesao.py."""
    cfg = obter_configuracao()
    fuso, tolerancia = cfg.zona, timedelta(minutes=cfg.tolerancia_minutos)
    hoje = comum.hoje_local(agora)
    primeiro_dia = hoje - timedelta(days=dias - 1)
    inicio, _ = janela_do_dia(primeiro_dia, fuso)
    _, fim = janela_do_dia(hoje, fuso)
    # Sem worker rodando, os dias anteriores podem não ter sido gerados: gera antes de contar.
    servico_doses.materializar(sessao, inicio, fim, fuso, cuidador_id=usuario.id)
    sessao.commit()

    linhas = sessao.execute(
        select(Administracao, Medicamento, Paciente)
        .join(Medicamento, Administracao.medicamento_id == Medicamento.id)
        .join(Paciente, Medicamento.paciente_id == Paciente.id)
        .where(
            Paciente.cuidador_id == usuario.id,
            Administracao.previsto_em >= inicio,
            Administracao.previsto_em < fim,
        )
    ).all()

    def resumo(doses: list[tuple[str, datetime]]) -> dict:
        a = calcular_adesao(doses, agora, tolerancia)
        return {
            "previstas": a.previstas,
            "tomadas": a.tomadas,
            "puladas": a.puladas,
            "sem_registro": a.sem_registro,
            "percentual": a.percentual,
        }

    por_paciente: dict[int, list] = defaultdict(list)
    por_medicamento: dict[int, list] = defaultdict(list)
    por_dia: dict[date, list] = defaultdict(list)
    nomes_pac: dict[int, str] = {}
    nomes_med: dict[int, tuple[int, str]] = {}
    todas = []
    for adm, med, pac in linhas:
        par = (adm.status, adm.previsto_em)
        todas.append(par)
        por_paciente[pac.id].append(par)
        por_medicamento[med.id].append(par)
        por_dia[adm.previsto_em.astimezone(fuso).date()].append(par)
        nomes_pac[pac.id] = pac.nome
        nomes_med[med.id] = (pac.id, med.nome)

    pacientes = []
    for pid, nome in sorted(nomes_pac.items(), key=lambda x: x[1]):
        meds = [
            AdesaoMedicamento(medicamento_id=mid, medicamento=mnome, **resumo(por_medicamento[mid]))
            for mid, (dono, mnome) in sorted(nomes_med.items(), key=lambda x: x[1][1])
            if dono == pid
        ]
        pacientes.append(
            AdesaoPaciente(
                paciente_id=pid, paciente=nome, medicamentos=meds, **resumo(por_paciente[pid])
            )
        )

    serie = []
    for i in range(dias):
        d = primeiro_dia + timedelta(days=i)
        r = resumo(por_dia.get(d, []))
        serie.append(AdesaoDia(dia=d, previstas=r["previstas"], tomadas=r["tomadas"]))

    return PainelSaida(
        dias=dias, geral=AdesaoSaida(**resumo(todas)), pacientes=pacientes, por_dia=serie
    )

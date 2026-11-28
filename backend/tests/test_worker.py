"""Ciclo de alertas do worker contra PostgreSQL real."""

from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest

from doseguia.modelos import Paciente
from doseguia.servicos import doses as servico
from doseguia.servicos.doses import ciclo_de_alertas
from tests.conftest import AGORA_PADRAO, novo_medicamento, novo_paciente

SP = ZoneInfo("America/Sao_Paulo")
TOL = timedelta(minutes=30)
CHAT = 555


@pytest.fixture
def paciente_com_remedio(cliente, sessao):
    """Paciente vinculado ao Telegram com remédio às 12:00 (= AGORA_PADRAO)."""
    p = novo_paciente(cliente, "Maria")
    novo_medicamento(cliente, p["id"], horarios=["12:00"], observacoes="Após o almoço")
    sessao.get(Paciente, p["id"]).telegram_chat_id = CHAT
    sessao.commit()
    return p


def test_alerta_no_horario_e_so_uma_vez(paciente_com_remedio, sessao):
    alertas = ciclo_de_alertas(sessao, AGORA_PADRAO, SP, TOL)
    assert len(alertas) == 1
    a = alertas[0]
    assert (a.chat_id, a.paciente, a.medicamento, a.quantidade) == (
        CHAT,
        "Maria",
        "Losartana",
        "1 comprimido",
    )
    assert not a.reenvio
    # Rodar de novo no mesmo minuto (ou outro worker em paralelo) não repete o alerta.
    assert ciclo_de_alertas(sessao, AGORA_PADRAO, SP, TOL) == []
    assert ciclo_de_alertas(sessao, AGORA_PADRAO + timedelta(minutes=1), SP, TOL) == []


def test_antes_do_horario_nao_alerta(paciente_com_remedio, sessao):
    assert ciclo_de_alertas(sessao, AGORA_PADRAO - timedelta(minutes=1), SP, TOL) == []


def test_sem_resposta_vira_atrasado_e_reenvia_uma_vez(paciente_com_remedio, sessao):
    ciclo_de_alertas(sessao, AGORA_PADRAO, SP, TOL)
    depois = AGORA_PADRAO + TOL
    alertas = ciclo_de_alertas(sessao, depois, SP, TOL)
    assert [a.reenvio for a in alertas] == [True]
    assert ciclo_de_alertas(sessao, depois + timedelta(minutes=5), SP, TOL) == []


def test_dose_respondida_nao_atrasa(paciente_com_remedio, sessao):
    (alerta,) = ciclo_de_alertas(sessao, AGORA_PADRAO, SP, TOL)
    servico.registrar(sessao, alerta.administracao_id, "tomado", "bot", AGORA_PADRAO, chat_id=CHAT)
    assert ciclo_de_alertas(sessao, AGORA_PADRAO + TOL, SP, TOL) == []


def test_worker_desligado_por_horas_nao_dispara_avalanche(paciente_com_remedio, sessao):
    """Volta 5 horas depois: marca como atrasado, mas não manda lembrete velho."""
    assert ciclo_de_alertas(sessao, AGORA_PADRAO + timedelta(hours=5), SP, TOL) == []


def test_bot_so_registra_dose_do_proprio_chat(paciente_com_remedio, sessao):
    (alerta,) = ciclo_de_alertas(sessao, AGORA_PADRAO, SP, TOL)
    with pytest.raises(servico.DoseNaoEncontrada):
        servico.registrar(
            sessao, alerta.administracao_id, "tomado", "bot", AGORA_PADRAO, chat_id=999
        )


def test_paciente_sem_telegram_nao_gera_envio(cliente, sessao):
    p = novo_paciente(cliente)
    novo_medicamento(cliente, p["id"], horarios=["12:00"])
    assert ciclo_de_alertas(sessao, AGORA_PADRAO, SP, TOL) == []


def test_falha_no_envio_libera_para_tentar_de_novo(paciente_com_remedio, sessao):
    (alerta,) = ciclo_de_alertas(sessao, AGORA_PADRAO, SP, TOL)
    servico.liberar_alerta(sessao, alerta)
    assert len(ciclo_de_alertas(sessao, AGORA_PADRAO + timedelta(minutes=1), SP, TOL)) == 1

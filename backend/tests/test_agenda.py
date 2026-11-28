"""Motor de agenda: testes por tabela de casos, sem banco nem relógio."""

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from doseguia.dominio.agenda import Prescricao, doses_previstas, janela_do_dia

SP = ZoneInfo("America/Sao_Paulo")  # UTC-3, sem horário de verão desde 2019
TODOS = frozenset(range(7))
# 2026-11-23 é segunda-feira
SEGUNDA = date(2026, 11, 23)


def p(horarios=("08:00",), dias=TODOS, inicio=date(2026, 11, 1), fim=None, mid=1):
    return Prescricao(mid, tuple(time.fromisoformat(h) for h in horarios), dias, inicio, fim)


def utc(dia: date, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime(dia.year, dia.month, dia.day, h, m, tzinfo=UTC)


def do_dia(prescricoes, dia=SEGUNDA):
    inicio, fim = janela_do_dia(dia, SP)
    return [
        (d.medicamento_id, d.previsto_em) for d in doses_previstas(prescricoes, inicio, fim, SP)
    ]


@pytest.mark.parametrize(
    ("caso", "prescricao", "esperado"),
    [
        ("um horário vira UTC", p(), [(1, utc(SEGUNDA, "11:00"))]),
        (
            "vários horários em ordem",
            p(horarios=("20:00", "08:00")),
            [(1, utc(SEGUNDA, "11:00")), (1, utc(SEGUNDA, "23:00"))],
        ),
        ("dia da semana fora da prescrição", p(dias=frozenset({1, 2})), []),
        ("só na segunda", p(dias=frozenset({0})), [(1, utc(SEGUNDA, "11:00"))]),
        ("tratamento ainda não começou", p(inicio=date(2026, 11, 24)), []),
        ("começa hoje", p(inicio=SEGUNDA), [(1, utc(SEGUNDA, "11:00"))]),
        ("termina hoje: ainda vale", p(fim=SEGUNDA), [(1, utc(SEGUNDA, "11:00"))]),
        ("terminou ontem", p(fim=date(2026, 11, 22)), []),
        ("uso contínuo (sem fim)", p(fim=None), [(1, utc(SEGUNDA, "11:00"))]),
        # 23:30 em SP = 02:30 UTC do dia seguinte, mas pertence ao dia local da segunda.
        (
            "horário noturno atravessa a data UTC",
            p(horarios=("23:30",)),
            [(1, utc(date(2026, 11, 24), "02:30"))],
        ),
        ("meia-noite local", p(horarios=("00:00",)), [(1, utc(SEGUNDA, "03:00"))]),
    ],
)
def test_casos(caso, prescricao, esperado):
    assert do_dia([prescricao]) == esperado, caso


def test_varios_medicamentos_intercalados():
    a = p(horarios=("08:00", "20:00"), mid=1)
    b = p(horarios=("12:00",), mid=2)
    assert [m for m, _ in do_dia([a, b])] == [1, 2, 1]


def test_janela_semiaberta():
    presc = [p(horarios=("08:00",))]
    exato = utc(SEGUNDA, "11:00")
    assert doses_previstas(presc, exato, exato.replace(minute=1), SP)  # início incluído
    assert not doses_previstas(presc, exato.replace(hour=10), exato, SP)  # fim excluído


def test_janela_de_varios_dias():
    inicio, _ = janela_do_dia(SEGUNDA, SP)
    _, fim = janela_do_dia(date(2026, 11, 29), SP)  # domingo
    dias_uteis = frozenset(range(5))
    assert len(doses_previstas([p(dias=dias_uteis)], inicio, fim, SP)) == 5


def test_janela_invertida_ou_vazia():
    inicio, fim = janela_do_dia(SEGUNDA, SP)
    assert doses_previstas([p()], fim, inicio, SP) == []


def test_exige_datetime_com_fuso():
    with pytest.raises(ValueError, match="fuso"):
        doses_previstas([p()], datetime(2026, 11, 23), datetime(2026, 11, 24), SP)  # noqa: DTZ001

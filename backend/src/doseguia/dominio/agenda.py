"""Motor de agenda: calcula as doses previstas de um período.

Função pura: não acessa banco, relógio nem rede. Recebe as prescrições e uma janela de tempo e
devolve, em ordem, os instantes em que cada dose deve ser administrada. Por ser pura, é testada
por tabela de casos (tests/test_agenda.py) e reaproveitada pela API e pelo worker.

Convenções:
- Dias da semana seguem ``date.weekday()``: 0 = segunda, 6 = domingo.
- Os horários são de relógio local (o fuso do cuidador). Os instantes devolvidos são em UTC.
- A janela é semiaberta: ``inicio <= dose < fim``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Prescricao:
    """O mínimo de um medicamento que o motor precisa saber."""

    medicamento_id: int
    horarios: tuple[time, ...]
    dias_semana: frozenset[int]
    data_inicio: date
    data_fim: date | None = None  # None = uso contínuo ou sem término definido

    def vale_no_dia(self, dia: date) -> bool:
        if dia < self.data_inicio:
            return False
        if self.data_fim is not None and dia > self.data_fim:
            return False
        return dia.weekday() in self.dias_semana


@dataclass(frozen=True, order=True)
class DosePrevista:
    previsto_em: datetime  # UTC
    medicamento_id: int


def _exigir_fuso(instante: datetime, nome: str) -> None:
    if instante.tzinfo is None:
        raise ValueError(f"{nome} precisa ter fuso horário (datetime 'aware').")


def doses_previstas(
    prescricoes: Iterable[Prescricao], inicio: datetime, fim: datetime, fuso: ZoneInfo
) -> list[DosePrevista]:
    """Doses de todas as prescrições com horário dentro de [inicio, fim)."""
    _exigir_fuso(inicio, "inicio")
    _exigir_fuso(fim, "fim")
    if fim <= inicio:
        return []

    prescricoes = list(prescricoes)
    primeiro_dia = inicio.astimezone(fuso).date()
    ultimo_dia = fim.astimezone(fuso).date()

    doses: set[DosePrevista] = set()  # set: horários repetidos não geram dose dupla
    dia = primeiro_dia
    while dia <= ultimo_dia:
        for p in prescricoes:
            if not p.vale_no_dia(dia):
                continue
            for hora in p.horarios:
                instante = datetime.combine(dia, hora, tzinfo=fuso).astimezone(UTC)
                if inicio <= instante < fim:
                    doses.add(DosePrevista(instante, p.medicamento_id))
        dia += timedelta(days=1)
    return sorted(doses)


def janela_do_dia(dia: date, fuso: ZoneInfo) -> tuple[datetime, datetime]:
    """Início e fim (UTC) de um dia de calendário no fuso informado."""
    inicio = datetime.combine(dia, time.min, tzinfo=fuso)
    fim = datetime.combine(dia + timedelta(days=1), time.min, tzinfo=fuso)
    return inicio.astimezone(UTC), fim.astimezone(UTC)

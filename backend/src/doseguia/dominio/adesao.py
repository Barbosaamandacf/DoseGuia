"""Cálculo de adesão ao tratamento (função pura).

Adesão = doses tomadas / doses que já deveriam ter sido resolvidas.

Uma dose entra na conta quando:
- foi registrada (tomada ou pulada), mesmo que antes do horário; ou
- o horário já passou há mais que a tolerância, mesmo sem registro ("sem registro").

Doses futuras ou ainda dentro da tolerância não contam: o cuidador ainda pode agir.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

TOMADO = "tomado"
PULADO = "pulado"


@dataclass(frozen=True)
class Adesao:
    previstas: int
    tomadas: int
    puladas: int
    sem_registro: int

    @property
    def percentual(self) -> float | None:
        """Percentual de 0 a 100, ou None quando ainda não há dose para avaliar."""
        if self.previstas == 0:
            return None
        return round(100 * self.tomadas / self.previstas, 1)


def calcular_adesao(
    doses: Iterable[tuple[str, datetime]], agora: datetime, tolerancia: timedelta
) -> Adesao:
    """``doses``: pares (status, previsto_em)."""
    tomadas = puladas = sem_registro = 0
    limite = agora - tolerancia
    for status, previsto_em in doses:
        if status == TOMADO:
            tomadas += 1
        elif status == PULADO:
            puladas += 1
        elif previsto_em <= limite:
            sem_registro += 1
    return Adesao(tomadas + puladas + sem_registro, tomadas, puladas, sem_registro)

from datetime import UTC, datetime, timedelta

from doseguia.dominio.adesao import calcular_adesao

AGORA = datetime(2026, 11, 23, 15, 0, tzinfo=UTC)
TOL = timedelta(minutes=30)


def h(horas_atras: float) -> datetime:
    return AGORA - timedelta(hours=horas_atras)


def test_sem_doses_nao_tem_percentual():
    a = calcular_adesao([], AGORA, TOL)
    assert a.previstas == 0
    assert a.percentual is None


def test_conta_tomadas_puladas_e_sem_registro():
    doses = [
        ("tomado", h(5)),
        ("tomado", h(4)),
        ("pulado", h(3)),
        ("atrasado", h(2)),  # venceu sem registro
        ("pendente", h(1)),  # venceu sem registro (worker parado)
    ]
    a = calcular_adesao(doses, AGORA, TOL)
    assert (a.previstas, a.tomadas, a.puladas, a.sem_registro) == (5, 2, 1, 2)
    assert a.percentual == 40.0


def test_dose_dentro_da_tolerancia_ainda_nao_conta():
    a = calcular_adesao([("pendente", h(0.25))], AGORA, TOL)
    assert a.previstas == 0


def test_dose_futura_nao_conta_mas_tomada_antecipada_conta():
    futura = AGORA + timedelta(hours=1)
    a = calcular_adesao([("pendente", futura), ("tomado", futura)], AGORA, TOL)
    assert (a.previstas, a.tomadas) == (1, 1)
    assert a.percentual == 100.0

"""API contra PostgreSQL real."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from doseguia.main import app
from tests.conftest import cliente_logado, novo_medicamento, novo_paciente


def test_rotas_exigem_login():
    c = TestClient(app)
    assert c.get("/api/pacientes").status_code == 401
    assert c.get("/api/doses").status_code == 401


def test_login_errado_nao_revela_se_email_existe(cliente):
    c = TestClient(app)
    errada = c.post("/api/auth/login", json={"email": "ana@teste.dev", "senha": "x"})
    inexistente = c.post("/api/auth/login", json={"email": "nao@existe.dev", "senha": "x"})
    assert errada.status_code == inexistente.status_code == 401
    assert errada.json() == inexistente.json()


def test_cookie_de_sessao_e_httponly(relogio_fixo):
    from tests.conftest import SENHA, criar_usuario

    criar_usuario("bia@teste.dev")
    r = TestClient(app).post("/api/auth/login", json={"email": "bia@teste.dev", "senha": SENHA})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie


def test_logout_invalida_sessao(cliente):
    assert cliente.post("/api/auth/logout").status_code == 204
    assert cliente.get("/api/auth/eu").status_code == 401


def test_crud_paciente(cliente):
    p = novo_paciente(cliente, "  Maria   da Silva ")
    assert p["nome"] == "Maria da Silva"
    assert p["link_telegram"] == f"https://t.me/doseguia_teste_bot?start={p['codigo_vinculo']}"
    r = cliente.put(f"/api/pacientes/{p['id']}", json={"nome": "Maria S.", "observacoes": "x"})
    assert r.json()["nome"] == "Maria S."
    assert [x["nome"] for x in cliente.get("/api/pacientes").json()] == ["Maria S."]


def test_cuidador_nao_ve_paciente_de_outro(cliente):
    p = novo_paciente(cliente)
    outro = cliente_logado("intrusa@teste.dev")
    assert outro.get(f"/api/pacientes/{p['id']}").status_code == 404
    assert outro.get("/api/pacientes").json() == []
    assert outro.get(f"/api/pacientes/{p['id']}/medicamentos").status_code == 404


def test_validacoes_de_medicamento(cliente):
    p = novo_paciente(cliente)
    url = f"/api/pacientes/{p['id']}/medicamentos"
    base = {
        "nome": "X",
        "dosagem": "1 mg",
        "quantidade_por_dose": "1",
        "unidade": "comprimido",
        "horarios": ["08:00"],
        "dias_semana": [0],
        "data_inicio": "2026-11-10",
    }
    casos = [
        {"uso_continuo": True, "data_fim": "2026-12-01"},  # contínuo com fim
        {"data_fim": "2026-11-01"},  # fim antes do início
        {"horarios": ["08:00", "08:00"]},  # horário repetido
        {"horarios": []},
        {"dias_semana": [7]},
        {"quantidade_por_dose": "0"},
    ]
    for extra in casos:
        assert cliente.post(url, json=base | {"nome": "Teste"} | extra).status_code == 422, extra


def test_banco_tambem_barra_dado_invalido(sessao):
    """Mesmo sem passar pela API, o CHECK do banco impede uso contínuo com data de término."""
    with pytest.raises(IntegrityError):
        sessao.execute(
            text(
                "INSERT INTO usuarios (nome, email, senha_hash) VALUES ('a','a@a','h');"
                "INSERT INTO pacientes (cuidador_id, nome, codigo_vinculo) VALUES (1,'p','c1');"
                "INSERT INTO medicamentos (paciente_id, nome, dosagem, quantidade_por_dose,"
                " unidade, dias_semana, data_inicio, data_fim, uso_continuo)"
                " VALUES (1,'m','1mg',1,'cp','{0}','2026-01-01','2026-02-01',true)"
            )
        )
    sessao.rollback()


def test_situacao_dos_tratamentos(cliente):
    p = novo_paciente(cliente)
    ativo = novo_medicamento(cliente, p["id"], nome="Ativo")
    encerrado = novo_medicamento(
        cliente, p["id"], nome="Encerrado", uso_continuo=False, data_fim="2026-11-20"
    )
    futuro = novo_medicamento(cliente, p["id"], nome="Futuro", data_inicio="2026-12-01")
    assert ativo["situacao"] == "ativo"
    assert encerrado["situacao"] == "encerrado"
    assert futuro["situacao"] == "a_iniciar"
    r = cliente.post(f"/api/medicamentos/{ativo['id']}/ativo?ativo=false")
    assert r.json()["situacao"] == "suspenso"


def test_doses_do_dia_e_registro(cliente, relogio_fixo):
    p = novo_paciente(cliente)
    novo_medicamento(cliente, p["id"])
    doses = cliente.get("/api/doses").json()
    assert [d["status"] for d in doses] == ["pendente", "pendente"]
    manha, noite = doses
    assert manha["previsto_em"].startswith("2026-11-23T11:00")  # 08:00 em SP

    r = cliente.post(f"/api/doses/{manha['id']}/registro", json={"status": "tomado"})
    assert r.status_code == 200
    assert r.json()["origem"] == "web"
    # Registrar duas vezes é recusado
    r = cliente.post(f"/api/doses/{manha['id']}/registro", json={"status": "pulado"})
    assert r.status_code == 409
    # 20:00 ainda está a mais de 2h (agora é 12:00): não dá para registrar adiantado
    r = cliente.post(f"/api/doses/{noite['id']}/registro", json={"status": "tomado"})
    assert r.status_code == 409


def test_chamar_doses_varias_vezes_nao_duplica(cliente):
    p = novo_paciente(cliente)
    novo_medicamento(cliente, p["id"])
    for _ in range(3):
        assert len(cliente.get("/api/doses").json()) == 2


def test_outro_cuidador_nao_registra_dose_alheia(cliente):
    p = novo_paciente(cliente)
    novo_medicamento(cliente, p["id"])
    dose = cliente.get("/api/doses").json()[0]
    outro = cliente_logado("intrusa@teste.dev")
    r = outro.post(f"/api/doses/{dose['id']}/registro", json={"status": "tomado"})
    assert r.status_code == 404


def test_editar_horario_refaz_so_as_doses_futuras(cliente, relogio_fixo):
    p = novo_paciente(cliente)
    m = novo_medicamento(cliente, p["id"])
    manha = cliente.get("/api/doses").json()[0]
    cliente.post(f"/api/doses/{manha['id']}/registro", json={"status": "tomado"})

    dados = {
        k: m[k]
        for k in (
            "nome",
            "dosagem",
            "quantidade_por_dose",
            "unidade",
            "dias_semana",
            "data_inicio",
            "uso_continuo",
        )
    }
    cliente.put(f"/api/medicamentos/{m['id']}", json=dados | {"horarios": ["08:00", "21:00"]})
    doses = cliente.get("/api/doses").json()
    horas = [(d["previsto_em"][11:16], d["status"]) for d in doses]
    assert horas == [("11:00", "tomado"), ("00:00", "pendente")]  # 21:00 SP = 00:00 UTC


def test_excluir_com_historico_exige_desativar(cliente):
    p = novo_paciente(cliente)
    novo_medicamento(cliente, p["id"])
    dose = cliente.get("/api/doses").json()[0]
    cliente.post(f"/api/doses/{dose['id']}/registro", json={"status": "tomado"})
    assert cliente.delete(f"/api/pacientes/{p['id']}").status_code == 409
    r = cliente.post(f"/api/pacientes/{p['id']}/ativo?ativo=false")
    assert r.json()["ativo"] is False
    assert cliente.get("/api/pacientes").json() == []
    assert len(cliente.get("/api/pacientes?incluir_inativos=true").json()) == 1


def test_excluir_sem_historico(cliente):
    p = novo_paciente(cliente)
    novo_medicamento(cliente, p["id"])
    cliente.get("/api/doses")
    assert cliente.delete(f"/api/pacientes/{p['id']}").status_code == 204


def test_historico_e_painel(cliente, relogio_fixo):
    p = novo_paciente(cliente, "Maria")
    novo_medicamento(cliente, p["id"], data_inicio="2026-11-22")  # ontem e hoje
    relogio_fixo.agora -= timedelta(days=1)
    ontem = cliente.get("/api/doses").json()
    relogio_fixo.agora += timedelta(days=1)
    cliente.post(f"/api/doses/{ontem[0]['id']}/registro", json={"status": "tomado"})
    cliente.post(f"/api/doses/{ontem[1]['id']}/registro", json={"status": "pulado"})

    painel = cliente.get("/api/painel?dias=7").json()
    # Ontem: 1 tomada + 1 pulada. Hoje 08:00 venceu sem registro; 20:00 ainda não conta.
    assert painel["geral"] == {
        "previstas": 3,
        "tomadas": 1,
        "puladas": 1,
        "sem_registro": 1,
        "percentual": 33.3,
    }
    assert painel["pacientes"][0]["paciente"] == "Maria"
    assert len(painel["por_dia"]) == 7
    assert painel["por_dia"][-2] == {"dia": "2026-11-22", "previstas": 2, "tomadas": 1}

    hist = cliente.get(f"/api/pacientes/{p['id']}/historico").json()
    assert [d["status"] for d in hist] == ["pendente", "pulado", "tomado"]


def test_receita_sem_chave_fica_desligada(cliente):
    r = cliente.post(
        "/api/receita/leitura", files={"arquivo": ("r.jpg", b"\xff\xd8\xff", "image/jpeg")}
    )
    assert r.status_code == 503

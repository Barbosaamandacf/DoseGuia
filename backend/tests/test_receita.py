"""Validação da resposta da IA: o que não passa no esquema é descartado, nunca "consertado"."""

import json

from doseguia.api.receita import interpretar_resposta


def test_aproveita_itens_validos_e_descarta_invalidos():
    texto = json.dumps(
        {
            "itens": [
                {
                    "nome": "Amoxicilina",
                    "dosagem": "500 mg",
                    "quantidade_por_dose": 1,
                    "unidade": "cápsula",
                    "horarios": ["08:00", "16:00"],
                    "dias_semana": [9, 0],
                    "duracao_dias": 7,
                    "uso_continuo": False,
                    "observacoes": "",
                },
                {"nome": "Sem campos obrigatórios"},
                {
                    "nome": "Horário inválido",
                    "dosagem": "",
                    "quantidade_por_dose": None,
                    "unidade": "",
                    "horarios": ["25:99"],
                    "dias_semana": [],
                    "duracao_dias": None,
                    "uso_continuo": False,
                    "observacoes": "",
                },
            ]
        }
    )
    (item,) = interpretar_resposta(texto)
    assert item.nome == "Amoxicilina"
    assert item.dias_semana == [0]  # dia 9 não existe: descartado


def test_json_quebrado_vira_lista_vazia():
    assert interpretar_resposta("isto não é json") == []
    assert interpretar_resposta("[1, 2]") == []

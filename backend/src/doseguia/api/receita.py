"""Leitura de receita com IA (Gemini): foto da receita -> sugestão de cadastro.

Limites de propósito:
- A IA só TRANSCREVE o que está escrito. O prompt proíbe inferir, completar ou sugerir dose.
- Nada é salvo aqui. A resposta só pré-preenche o formulário, e o cuidador confere e salva.
- A resposta da IA é validada pelo mesmo esquema Pydantic; o que não passar é descartado.
- A imagem não é guardada. A chave da API fica só no servidor (.env), nunca no navegador.
"""

from __future__ import annotations

import base64
import json
import logging

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import ValidationError

from doseguia.api.esquemas import ReceitaItem, ReceitaSaida
from doseguia.config import obter_configuracao
from doseguia.modelos import Usuario
from doseguia.seguranca import usuario_atual

log = logging.getLogger(__name__)
rotas = APIRouter(prefix="/api")

TIPOS_ACEITOS = {"image/jpeg", "image/png", "image/webp"}
TAMANHO_MAXIMO = 5 * 1024 * 1024
AVISO = (
    "Sugestão gerada por IA a partir da foto. Confira cada campo com a receita antes de salvar. "
    "O DoseGuia não substitui a orientação do médico ou do farmacêutico."
)

PROMPT = """Você transcreve receitas médicas para um sistema de lembretes.
Regras obrigatórias:
- Copie apenas o que está escrito. Não deduza, não complete e não corrija doses ou horários.
- Se um campo não estiver legível ou não constar, deixe vazio ("" , lista vazia ou null).
- horarios: só quando a receita indicar horários ou intervalo claro (ex.: "de 8 em 8 horas"
  a partir de um horário escrito). Formato HH:MM. Se houver só o intervalo, deixe a lista vazia
  e escreva o intervalo em observacoes.
- dias_semana: 0=segunda ... 6=domingo. "Todos os dias" ou sem indicação = [0,1,2,3,4,5,6].
- duracao_dias: número de dias de tratamento, se escrito ("por 7 dias" -> 7).
- uso_continuo: true só se a receita disser "uso contínuo".
- observacoes: instruções escritas (ex.: "em jejum", "após o almoço").
Responda somente com o JSON pedido."""

ESQUEMA = {
    "type": "object",
    "properties": {
        "itens": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nome": {"type": "string"},
                    "dosagem": {"type": "string"},
                    "quantidade_por_dose": {"type": "number", "nullable": True},
                    "unidade": {"type": "string"},
                    "horarios": {"type": "array", "items": {"type": "string"}},
                    "dias_semana": {"type": "array", "items": {"type": "integer"}},
                    "duracao_dias": {"type": "integer", "nullable": True},
                    "uso_continuo": {"type": "boolean"},
                    "observacoes": {"type": "string"},
                },
                "required": [
                    "nome",
                    "dosagem",
                    "quantidade_por_dose",
                    "unidade",
                    "horarios",
                    "dias_semana",
                    "duracao_dias",
                    "uso_continuo",
                    "observacoes",
                ],
            },
        }
    },
    "required": ["itens"],
}


def interpretar_resposta(texto: str) -> list[ReceitaItem]:
    """Valida o JSON devolvido pela IA. Itens inválidos são descartados, não corrigidos."""
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError:
        return []
    itens = []
    for bruto in dados.get("itens", []) if isinstance(dados, dict) else []:
        try:
            item = ReceitaItem.model_validate(bruto)
        except ValidationError:
            continue
        if not item.nome.strip():
            continue
        item.dias_semana = sorted({d for d in item.dias_semana if 0 <= d <= 6}) or list(range(7))
        itens.append(item)
    return itens


@rotas.post("/receita/leitura", response_model=ReceitaSaida)
async def ler_receita(
    arquivo: UploadFile = File(...),
    _usuario: Usuario = Depends(usuario_atual),
) -> ReceitaSaida:
    cfg = obter_configuracao()
    if not cfg.gemini_api_key:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Leitura de receita desligada: configure DOSEGUIA_GEMINI_API_KEY.",
        )
    if arquivo.content_type not in TIPOS_ACEITOS:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Envie uma foto JPG, PNG ou WEBP."
        )
    conteudo = await arquivo.read(TAMANHO_MAXIMO + 1)
    if len(conteudo) > TAMANHO_MAXIMO:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "A foto passa de 5 MB.")

    corpo = {
        "contents": [
            {
                "parts": [
                    {"text": PROMPT},
                    {
                        "inline_data": {
                            "mime_type": arquivo.content_type,
                            "data": base64.b64encode(conteudo).decode(),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseSchema": ESQUEMA,
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg.gemini_modelo}:generateContent"
    try:
        async with httpx.AsyncClient(timeout=60) as cliente:
            resposta = await cliente.post(
                url, json=corpo, headers={"x-goog-api-key": cfg.gemini_api_key}
            )
        resposta.raise_for_status()
        texto = resposta.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as erro:
        # Não registra a resposta nem a imagem: podem conter dados de saúde.
        log.warning("Falha na leitura de receita: %s", type(erro).__name__)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Não foi possível ler a receita agora. Tente de novo."
        ) from None
    return ReceitaSaida(itens=interpretar_resposta(texto), aviso=AVISO)

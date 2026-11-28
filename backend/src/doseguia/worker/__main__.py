"""Worker de alertas. Uso: python -m doseguia.worker

A cada minuto roda ``ciclo_de_alertas`` (servicos/doses.py) e envia os lembretes.

- Com DOSEGUIA_TELEGRAM_TOKEN: bot do Telegram em modo polling (não precisa de URL pública).
  Comandos: /start <código> vincula o chat ao paciente; /hoje lista as doses do dia.
  Cada lembrete vem com os botões "Tomei" e "Pulei", que gravam o registro.
- Sem token: modo simulado, os lembretes saem só no log (bom para demonstrar sem Telegram).

O acesso ao banco é síncrono (SQLAlchemy); dentro do bot ele roda em thread separada
(``asyncio.to_thread``) para não travar o loop assíncrono do Telegram.
"""

from __future__ import annotations

import asyncio
import html
import logging
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from doseguia.config import obter_configuracao
from doseguia.db import nova_sessao
from doseguia.dominio.agenda import janela_do_dia
from doseguia.modelos import Administracao, Medicamento, Paciente
from doseguia.servicos import doses as servico

log = logging.getLogger("doseguia.worker")
INTERVALO_SEGUNDOS = 60
ROTULO_STATUS = {
    "pendente": "⏳ pendente",
    "tomado": "✅ tomado",
    "pulado": "⏭️ pulado",
    "atrasado": "⚠️ atrasado",
}


def _agora() -> datetime:
    return datetime.now(UTC)


def rodar_ciclo() -> list[servico.Alerta]:
    cfg = obter_configuracao()
    with nova_sessao() as sessao:
        return servico.ciclo_de_alertas(
            sessao, _agora(), cfg.zona, timedelta(minutes=cfg.tolerancia_minutos)
        )


def texto_alerta(a: servico.Alerta) -> str:
    """Mensagem curta e direta, pensada para leitura rápida no celular."""
    hora = a.previsto_em.astimezone(obter_configuracao().zona).strftime("%H:%M")
    titulo = (
        "⚠️ <b>Lembrete: dose ainda sem registro</b>" if a.reenvio else "💊 <b>Hora do remédio</b>"
    )
    linhas = [
        titulo,
        "",
        f"<b>{html.escape(a.paciente)}</b>",
        f"{html.escape(a.medicamento)} {html.escape(a.dosagem)}",
        f"Quantidade: {html.escape(a.quantidade)}",
        f"Horário: {hora}",
    ]
    if a.observacoes:
        linhas.append(f"Obs.: {html.escape(a.observacoes)}")
    return "\n".join(linhas)


def vincular(codigo: str, chat_id: int) -> str | None:
    """Liga o chat ao paciente dono do código. Devolve o nome do paciente ou None."""
    with nova_sessao() as sessao:
        paciente = sessao.scalars(
            select(Paciente).where(Paciente.codigo_vinculo == codigo.strip().lower())
        ).one_or_none()
        if paciente is None:
            return None
        paciente.telegram_chat_id = chat_id
        sessao.commit()
        return paciente.nome


def doses_de_hoje(chat_id: int) -> str:
    cfg = obter_configuracao()
    fuso = cfg.zona
    hoje = _agora().astimezone(fuso).date()
    inicio, fim = janela_do_dia(hoje, fuso)
    with nova_sessao() as sessao:
        servico.materializar_dia(sessao, hoje, fuso)
        sessao.commit()
        linhas = sessao.execute(
            select(Administracao, Medicamento, Paciente)
            .join(Medicamento, Administracao.medicamento_id == Medicamento.id)
            .join(Paciente, Medicamento.paciente_id == Paciente.id)
            .where(
                Paciente.telegram_chat_id == chat_id,
                Administracao.previsto_em >= inicio,
                Administracao.previsto_em < fim,
            )
            .order_by(Administracao.previsto_em)
        ).all()
    if not linhas:
        return "Nenhuma dose prevista para hoje nos pacientes vinculados a este chat."
    saida = ["<b>Doses de hoje</b>", ""]
    for adm, med, pac in linhas:
        hora = adm.previsto_em.astimezone(fuso).strftime("%H:%M")
        saida.append(
            f"{hora} · {html.escape(pac.nome)} · {html.escape(med.nome)} "
            f"{html.escape(med.dosagem)} · {ROTULO_STATUS[adm.status]}"
        )
    return "\n".join(saida)


def registrar_pelo_bot(dose_id: int, status: str, chat_id: int) -> str:
    with nova_sessao() as sessao:
        try:
            servico.registrar(sessao, dose_id, status, "bot", _agora(), chat_id=chat_id)
        except servico.DoseNaoEncontrada:
            return "Dose não encontrada para este chat."
        except servico.RegistroInvalido as erro:
            return str(erro)
    return "Registrado: tomou ✅" if status == "tomado" else "Registrado: pulou ⏭️"


# --- Modo simulado --------------------------------------------------------------------------


def executar_simulado() -> None:
    log.warning("DOSEGUIA_TELEGRAM_TOKEN vazio: modo simulado, alertas só no log.")
    while True:
        try:
            for alerta in rodar_ciclo():
                log.info(
                    "ALERTA (simulado) para chat %s:\n%s", alerta.chat_id, texto_alerta(alerta)
                )
        except Exception:
            log.exception("Falha no ciclo de alertas; tentando de novo no próximo minuto.")
        time.sleep(INTERVALO_SEGUNDOS)


# --- Telegram -------------------------------------------------------------------------------


def executar_telegram(token: str) -> None:
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
    from telegram.constants import ParseMode
    from telegram.ext import (
        Application,
        CallbackQueryHandler,
        CommandHandler,
        ContextTypes,
    )

    async def ciclo(contexto: ContextTypes.DEFAULT_TYPE) -> None:
        try:
            alertas = await asyncio.to_thread(rodar_ciclo)
        except Exception:
            log.exception("Falha no ciclo de alertas.")
            return
        for a in alertas:
            botoes = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("✅ Tomei", callback_data=f"d:{a.administracao_id}:t"),
                        InlineKeyboardButton("⏭️ Pulei", callback_data=f"d:{a.administracao_id}:p"),
                    ]
                ]
            )
            try:
                await contexto.bot.send_message(
                    a.chat_id, texto_alerta(a), parse_mode=ParseMode.HTML, reply_markup=botoes
                )
            except Exception:
                log.exception("Falha ao enviar alerta %s; será reenviado.", a.administracao_id)
                await asyncio.to_thread(_liberar, a)

    async def start(update: Update, contexto: ContextTypes.DEFAULT_TYPE) -> None:
        if not contexto.args:
            await update.message.reply_text(
                "Olá! Para receber os lembretes, abra o cadastro do paciente no DoseGuia e use o "
                "link ou envie aqui: /start <código>"
            )
            return
        nome = await asyncio.to_thread(vincular, contexto.args[0], update.effective_chat.id)
        if nome is None:
            await update.message.reply_text("Código não encontrado. Confira no cadastro.")
        else:
            await update.message.reply_text(
                f"Pronto! Este chat vai receber os lembretes de {nome}. Use /hoje para ver as "
                "doses do dia."
            )

    async def hoje(update: Update, contexto: ContextTypes.DEFAULT_TYPE) -> None:
        texto = await asyncio.to_thread(doses_de_hoje, update.effective_chat.id)
        await update.message.reply_text(texto, parse_mode=ParseMode.HTML)

    async def botao(update: Update, contexto: ContextTypes.DEFAULT_TYPE) -> None:
        consulta = update.callback_query
        try:
            _, dose, acao = consulta.data.split(":")
            status = {"t": "tomado", "p": "pulado"}[acao]
            dose_id = int(dose)
        except (ValueError, KeyError, AttributeError):
            await consulta.answer("Botão inválido.")
            return
        resposta = await asyncio.to_thread(
            registrar_pelo_bot, dose_id, status, update.effective_chat.id
        )
        await consulta.answer(resposta)
        if resposta.startswith("Registrado"):
            await consulta.edit_message_text(
                f"{consulta.message.text_html}\n\n<b>{resposta}</b>", parse_mode=ParseMode.HTML
            )

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("hoje", hoje))
    app.add_handler(CallbackQueryHandler(botao, pattern=r"^d:\d+:[tp]$"))
    app.job_queue.run_repeating(ciclo, interval=INTERVALO_SEGUNDOS, first=1)
    log.info("Bot do Telegram iniciado (polling).")
    app.run_polling(allowed_updates=["message", "callback_query"])


def _liberar(alerta: servico.Alerta) -> None:
    with nova_sessao() as sessao:
        servico.liberar_alerta(sessao, alerta)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # O httpx do bot registra cada requisição com o token na URL: silenciar.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    token = obter_configuracao().telegram_token
    if token:
        executar_telegram(token)
    else:
        executar_simulado()


if __name__ == "__main__":
    main()

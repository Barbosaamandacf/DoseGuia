"""Aplicação FastAPI. Em produção (imagem Docker) também serve o site (SPA) na mesma origem, o que
dispensa CORS e permite o cookie SameSite=Strict."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from doseguia.api.receita import rotas as rotas_receita
from doseguia.api.rotas import rotas
from doseguia.config import obter_configuracao


def criar_app() -> FastAPI:
    app = FastAPI(
        title="DoseGuia",
        description="Controle e acompanhamento de medicamentos. O sistema lembra; não orienta.",
        version="0.1.0",
    )
    app.include_router(rotas)
    app.include_router(rotas_receita)

    @app.get("/api/saude", include_in_schema=False)
    def saude() -> dict[str, str]:
        return {"status": "ok"}

    @app.middleware("http")
    async def cabecalhos_seguranca(request: Request, call_next):
        resposta = await call_next(request)
        resposta.headers.setdefault("X-Content-Type-Options", "nosniff")
        resposta.headers.setdefault("X-Frame-Options", "DENY")
        resposta.headers.setdefault("Referrer-Policy", "same-origin")
        if request.url.path.startswith("/api"):
            resposta.headers.setdefault("Cache-Control", "no-store")
        return resposta

    estatico = obter_configuracao().diretorio_estatico
    if estatico and Path(estatico, "index.html").exists():
        raiz = Path(estatico)
        app.mount("/assets", StaticFiles(directory=raiz / "assets"), name="assets")

        @app.get("/{caminho:path}", include_in_schema=False)
        def spa(caminho: str):
            if caminho.startswith("api/"):
                return JSONResponse({"detail": "Não encontrado."}, status_code=404)
            arquivo = (raiz / caminho).resolve()
            if caminho and arquivo.is_file() and arquivo.is_relative_to(raiz.resolve()):
                return FileResponse(arquivo)
            return FileResponse(raiz / "index.html")

    return app


app = criar_app()

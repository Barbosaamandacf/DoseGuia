# CLAUDE.md (DoseGuia)

Complementa o `CLAUDE.md` da pasta `Projects`. Fonte da verdade sobre arquitetura, o que é real e
o que é pendência.

## O que é

Controle e acompanhamento de medicamentos para pacientes e cuidadores. Projeto do Bootcamp e de
portfólio. **Só dados fictícios.** Regra de produto inegociável: o sistema lembra, não orienta;
nenhuma função sugere, altera ou valida dose (inclusive a IA).

## Mapa

| Caminho | Papel |
| --- | --- |
| `backend/src/doseguia/dominio/agenda.py` | Motor puro: doses previstas de um período. Sem banco/relógio |
| `backend/src/doseguia/dominio/adesao.py` | Cálculo puro de adesão (o que conta, tolerância) |
| `backend/src/doseguia/servicos/doses.py` | Materializar doses, ciclo de alertas, registrar tomado/pulado |
| `backend/src/doseguia/api/rotas.py` | Rotas REST (`/api`). `comum.py`: relógio injetável e montagem das respostas |
| `backend/src/doseguia/api/receita.py` | Leitura de receita com Gemini (opcional) |
| `backend/src/doseguia/worker/__main__.py` | Worker: bot do Telegram ou modo simulado |
| `backend/src/doseguia/modelos.py` | Tabelas e CHECKs. Mudou aqui: gerar migration |
| `backend/src/doseguia/seed.py` | Conta demo, 2 pacientes fictícios, 14 dias de histórico |
| `frontend/src/paginas/` | Hoje, Pacientes, PacienteDetalhe, PacienteForm, MedicamentoForm, Painel |
| `docs/requisitos.md`, `docs/decisoes.md` | Requisitos e registro de decisões |

## Comandos

```bash
docker compose up -d banco                      # Postgres em 127.0.0.1:5432 (+ banco doseguia_teste)
cd backend && .venv/Scripts/pytest              # 47 testes, exige o banco no ar
.venv/Scripts/ruff check . && .venv/Scripts/ruff format --check .
.venv/Scripts/alembic revision --autogenerate -m "..."   # após mudar modelos.py
cd frontend && npm run build                    # tsc + vite
docker compose --profile app up --build         # stack completa em http://127.0.0.1:8000
```

## Armadilhas

- **Use `127.0.0.1`, não `localhost`, na URL do banco no Windows.** `localhost` resolve para IPv6
  primeiro e a conexão trava (o Postgres do Docker só escuta IPv4 no host).
- Vite escuta em `localhost:5173` (não em 127.0.0.1).
- Dias da semana: **0 = segunda ... 6 = domingo** (`date.weekday()`), não o padrão do JS
  (0 = domingo).
- O `.env` fica na raiz; a configuração procura `../.env` e `.env`, então rodar a partir de
  `backend/` funciona.
- Os testes fazem `downgrade base` + `upgrade head` no banco `doseguia_teste` e truncam as
  tabelas a cada teste. Nunca apontar `DOSEGUIA_TEST_DATABASE_URL` para o banco de desenvolvimento.
- `GET /api/doses` e `GET /api/painel` **gravam** doses (materializam) antes de ler. É de
  propósito: a agenda funciona mesmo com o worker parado. Idempotente.

## Real vs pendente

Real e testado: CRUD de pacientes e medicamentos, regras de exclusão/desativação, agenda do dia,
registro web, ciclo de alertas (idempotência, atraso, reenvio único, falha de envio), painel,
histórico, isolamento entre cuidadores, validação da resposta da IA.

Real, mas **não testado automaticamente**: integração com a API do Telegram (só a lógica por trás
dos botões é testada) e a chamada HTTP ao Gemini (só a validação da resposta é testada). O
frontend não tem testes automatizados (só typecheck e build).

Pendente (documentado no README): deploy público, cadastro de contas e recuperação de senha,
limite de tentativas de login, vários chats por paciente, estoque de remédios, horários por
intervalo.

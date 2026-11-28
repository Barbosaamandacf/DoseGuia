# DoseGuia

[![CI](https://github.com/Barbosaamandacf/DoseGuia/actions/workflows/ci.yml/badge.svg)](https://github.com/Barbosaamandacf/DoseGuia/actions/workflows/ci.yml)

Sistema de controle e acompanhamento de medicamentos para pacientes e cuidadores. Organiza
horários, doses e duração dos tratamentos, avisa no Telegram na hora de cada dose e mostra o
quanto do tratamento está sendo cumprido.

> Projeto acadêmico (disciplina de Bootcamp) e de portfólio. Usa **somente dados fictícios**.
> O DoseGuia **lembra, não orienta**: não sugere, altera nem valida medicamentos ou doses.

## O problema

A ideia nasceu de algo que vi no trabalho e na minha família: cuidar de uma pessoa idosa que toma
vários remédios, cada um com horário, dose, dias da semana e duração diferentes. Sem organização,
aparecem os esquecimentos, as doses dobradas e a dúvida "ela já tomou o das 8h?". O DoseGuia
centraliza essas informações e transforma a receita numa agenda com lembretes.

## O que o sistema faz

- **Pacientes:** cadastro, consulta, edição, desativação (preserva o histórico) e exclusão
  (só quando não há doses registradas).
- **Medicamentos:** nome, dosagem, quantidade por vez, vários horários, dias da semana, início,
  término ou uso contínuo e observações. Situação calculada: em tratamento, ainda vai começar,
  encerrado ou suspenso.
- **Hoje:** a agenda do dia em ordem de horário, com um toque para marcar "Tomou" ou "Pulou".
- **Lembretes no Telegram:** na hora da dose o cuidador recebe a mensagem com os botões
  "Tomei" e "Pulei". Sem resposta em 30 minutos, a dose vira "atrasada" e o lembrete é reenviado
  uma única vez.
- **Histórico:** cada dose prevista, quando e por onde (site ou Telegram) foi registrada.
- **Acompanhamento (painel de adesão):** percentual de doses tomadas no período, por paciente,
  por medicamento e dia a dia.
- **Leitura de receita com IA (opcional):** a foto da receita pré-preenche o cadastro. A IA só
  transcreve, e nada é salvo sem a revisão do cuidador.

## Arquitetura

```mermaid
flowchart LR
    C[Cuidador<br/>navegador] -->|HTTPS, cookie de sessão| API[API FastAPI<br/>+ site React]
    API --> DB[(PostgreSQL)]
    W[Worker de alertas<br/>a cada minuto] --> DB
    W -->|lembrete com botões| T[Telegram]
    T -->|Tomei / Pulei| W
    API -->|foto da receita| G[Gemini<br/>saída em JSON Schema]
```

Três serviços no Docker Compose: **banco**, **api** (que também serve o site) e **worker**. API e
worker usam a mesma imagem e a mesma camada de serviço; só o processo muda.

## Stack

| Camada | Tecnologia |
| --- | --- |
| Backend | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Pydantic |
| Banco | PostgreSQL 17 (CHECK, UNIQUE, `ON CONFLICT`, `FOR UPDATE SKIP LOCKED`) |
| Worker | python-telegram-bot (polling + JobQueue/APScheduler) |
| Frontend | React 19, TypeScript, Vite, TanStack Query, React Router |
| IA | Gemini API com saída estruturada (JSON Schema), validada por Pydantic |
| Entrega | Docker (imagem única, multi-stage), Docker Compose, GitHub Actions |

## Decisões de engenharia

- **Motor de agenda puro.** [`dominio/agenda.py`](backend/src/doseguia/dominio/agenda.py) calcula
  as doses de um período sem banco, relógio nem rede. Por isso é testado por tabela de casos
  (dia da semana fora, tratamento que termina hoje, horário noturno que vira o dia em UTC) e é o
  mesmo código usado pela API e pelo worker.
- **Alertas idempotentes.** Cada dose é única no banco por (medicamento, horário previsto) e é
  criada com `ON CONFLICT DO NOTHING`. O worker reserva os alertas com `FOR UPDATE SKIP LOCKED`:
  rodar duas vezes, ou dois workers em paralelo, não duplica lembrete. Se o envio ao Telegram
  falha, a reserva é desfeita e o próximo ciclo tenta de novo.
- **Sem avalanche de lembretes.** Se o worker ficar horas desligado, ao voltar ele marca as doses
  perdidas como atrasadas, mas não dispara mensagens velhas.
- **Integridade no banco, não só na tela.** Uso contínuo não aceita data de término, dias da
  semana ficam entre 0 e 6, dose tomada sempre tem quando e por onde foi registrada. Um teste
  prova que o banco recusa o dado inválido mesmo sem passar pela API.
- **Editar não reescreve o passado.** Mudar horário ou suspender um remédio apaga só as doses
  futuras ainda não respondidas; o histórico fica intacto.
- **Fuso horário.** Instantes em UTC no banco; horários de remédio interpretados em
  `America/Sao_Paulo`.
- **Segurança.** Senha com Argon2id; sessão em cookie HttpOnly e SameSite=Strict, com só o hash
  do token no banco; cada consulta é filtrada pelo cuidador logado (outro cuidador recebe 404);
  no Telegram, só o chat vinculado ao paciente consegue registrar as doses dele; a chave da IA
  fica só no servidor.
- **IA com limites.** O prompt proíbe deduzir ou completar dose. A resposta passa pelo mesmo
  esquema Pydantic da API, item inválido é descartado (não "consertado") e o resultado só
  pré-preenche o formulário.
- **Acessibilidade.** Fonte base de 18px, alvos de toque de 48px, contraste AA, foco visível,
  status sempre com ícone e texto (nunca só cor), gráfico com rótulos acessíveis e tabela.

## Como rodar

Pré-requisitos: Docker. Para desenvolver fora do Docker: Python 3.13 e Node 24.

```bash
cp .env.example .env          # ajuste a senha do seed; token do Telegram é opcional
docker compose --profile app up --build
```

Abra http://127.0.0.1:8000 e entre com `DOSEGUIA_SEED_EMAIL` / `DOSEGUIA_SEED_SENHA` do `.env`.
O seed cria dois pacientes fictícios com 14 dias de histórico.

### Desenvolvimento (com recarga automática)

```bash
docker compose up -d banco
cd backend
python -m venv .venv && .venv/Scripts/activate      # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head && python -m doseguia.seed
uvicorn doseguia.main:app --reload --port 8000      # API
python -m doseguia.worker                           # worker (outro terminal)
cd ../frontend && npm install && npm run dev        # site em http://localhost:5173
```

### Ligar os lembretes no Telegram

1. No Telegram, fale com o **@BotFather**, crie um bot e copie o token.
2. No `.env`: `DOSEGUIA_TELEGRAM_TOKEN=<token>` e `DOSEGUIA_TELEGRAM_BOT_USERNAME=<nome_do_bot>`.
3. Reinicie o worker. Na página do paciente, use o link "Abrir o bot no Telegram" (ou envie
   `/start <código>` ao bot). Pronto: os lembretes daquele paciente chegam nesse chat.
4. No bot, `/hoje` lista as doses do dia.

Sem token, o worker roda em **modo simulado** e escreve os lembretes no log.

### Ligar a leitura de receita

Gere uma chave no Google AI Studio e preencha `DOSEGUIA_GEMINI_API_KEY` no `.env`. Sem chave, o
botão aparece, mas a API responde que a função está desligada. Use só receitas fictícias.

## Testes

```bash
docker compose up -d banco
cd backend && pytest       # 47 testes: motor puro, adesão, API e worker contra PostgreSQL real
ruff check . && ruff format --check .
cd ../frontend && npm run build
```

O CI (GitHub Actions) roda tudo isso e ainda constrói a imagem Docker.

## Limitações conhecidas

- **Deploy público ainda não feito.** O worker precisa ficar ligado o tempo todo, então
  hospedagem serverless (Vercel) não serve e planos gratuitos que "dormem" perdem lembretes.
  Roda localmente com Docker Compose.
- **Uma conta por cuidador, sem cadastro aberto.** Contas são criadas pelo seed. Os dados já são
  separados por cuidador, mas não há tela de criar conta, recuperar senha nem limite de tentativas
  de login.
- **Um chat de Telegram por paciente.** Vários cuidadores do mesmo paciente ainda não recebem
  todos juntos.
- **Estoque de remédio e receitas com intervalo ("de 8 em 8 horas")** não são tratados: os
  horários são cadastrados explicitamente.
- Após mudar um horário, a dose antiga do próprio dia que já passou continua no histórico como
  "sem registro".

## Aviso

O DoseGuia é uma ferramenta de organização. Não substitui a orientação de médicos e
farmacêuticos. Qualquer mudança de medicamento, dose ou horário deve ser feita com o
profissional de saúde.

## Licença

[MIT](LICENSE).

# Banco de dados: runbook

PostgreSQL 17. Migrations com Alembic em `backend/migrations/versions/`.

| Migration | O que faz | Destrutiva? | Aplicada em |
| --- | --- | --- | --- |
| `0001_esquema_inicial` | Cria usuarios, sessoes, pacientes, medicamentos, horarios, administracoes | não | dev local |

## Comandos (a partir de `backend/`)

```bash
alembic upgrade head                 # aplica o que falta
alembic revision --autogenerate -m "descrição"   # depois de mudar modelos.py; revisar o arquivo gerado
python -m doseguia.seed              # conta demo + dados fictícios (não faz nada se a conta existe)
```

No Docker Compose, o serviço `api` roda `alembic upgrade head` e o seed ao subir.

## Cuidados

- `alembic downgrade base` **apaga todas as tabelas**. Só em ambiente descartável.
- O banco `doseguia_teste` é recriado pelos testes a cada execução. Nunca usar para dados.
- Para zerar o ambiente local: `docker compose down -v` (apaga o volume `dados_postgres`).
- Não há dado real. Se algum dia houver, fazer dump antes de qualquer migration destrutiva e
  registrar aqui.

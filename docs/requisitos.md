# Requisitos

Levantamento a partir da proposta do Bootcamp. Status: **feito**, **parcial** ou **pendente**.

## Atores

- **Cuidador(a):** usa o site e recebe os lembretes. É dono dos cadastros.
- **Paciente:** a pessoa que toma os medicamentos. Pode ser o próprio usuário.

## Requisitos funcionais

| Id | Requisito | Status |
| --- | --- | --- |
| RF01 | Cadastrar, consultar e editar pacientes | feito |
| RF02 | Desativar paciente preservando o histórico; excluir só sem doses registradas | feito |
| RF03 | Cadastrar medicamento com nome, dosagem, quantidade por vez, horários, dias da semana, início, término ou uso contínuo e observações | feito |
| RF04 | Editar, suspender, retomar e excluir medicamento (exclusão só sem histórico) | feito |
| RF05 | Listar medicamentos do paciente separando em tratamento, a iniciar e encerrados/suspensos | feito |
| RF06 | Identificar medicamentos de uso contínuo | feito |
| RF07 | Mostrar a agenda do dia em ordem de horário, navegando entre dias | feito |
| RF08 | Registrar dose como tomada ou pulada (site e Telegram) | feito |
| RF09 | Enviar lembrete no horário programado | feito (Telegram) |
| RF10 | Reenviar lembrete uma vez quando a dose fica sem resposta | feito |
| RF11 | Respeitar dias da semana e período do tratamento nos lembretes | feito |
| RF12 | Consultar o histórico de administrações | feito (30 dias) |
| RF13 | Painel de adesão por período, paciente, medicamento e dia | feito |
| RF14 | Pré-preencher o cadastro a partir da foto da receita, com revisão | feito (opcional) |
| RF15 | Vários cuidadores por paciente | pendente |
| RF16 | Controle de estoque e aviso de reposição | pendente |

## Requisitos não funcionais

| Id | Requisito | Como foi atendido |
| --- | --- | --- |
| RNF01 | Facilidade de uso | Tela inicial "Hoje", um toque para registrar, linguagem simples |
| RNF02 | Acessibilidade | Fonte 18px, alvos de 48px, contraste AA, foco visível, status com ícone e texto, rótulos para leitor de tela |
| RNF03 | Clareza dos horários | Agenda em ordem, horário em destaque, situação do tratamento por etiqueta |
| RNF04 | Segurança | Argon2id, cookie HttpOnly/SameSite=Strict, isolamento por cuidador, segredos fora do Git |
| RNF05 | Integridade dos dados | CHECK, UNIQUE e FK no PostgreSQL; histórico nunca é reescrito |
| RNF06 | Manutenção e evolução | Motor puro, camadas separadas, 47 testes, CI, migrations versionadas |
| RNF07 | Não substituir orientação médica | Aviso fixo na tela e no README; nenhuma função sugere dose |

## Regras de negócio

- RN01: medicamento de uso contínuo não tem data de término.
- RN02: data de término não pode ser anterior ao início.
- RN03: uma dose pode ser registrada até 2 horas antes do horário, e só uma vez.
- RN04: sem registro 30 minutos após o horário, a dose fica "atrasada".
- RN05: editar ou suspender um medicamento só altera doses futuras ainda não respondidas.
- RN06: adesão = tomadas / doses que já poderiam ter sido registradas.

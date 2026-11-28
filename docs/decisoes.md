# Registro de decisões

Cada decisão com o motivo e o que foi descartado. Serve também como roteiro para explicar o
projeto numa entrevista.

## D1. Alertas pelo Telegram, não por notificação do navegador

Idosos e cuidadores raramente deixam uma aba aberta, e notificação web no iPhone só funciona com
o site instalado como app. O Telegram é gratuito, chega no celular mesmo com o site fechado e tem
botões na própria mensagem. Descartado: WhatsApp (a API oficial é paga e exige aprovação de
empresa), e-mail (ninguém abre e-mail na hora do remédio), SMS (pago).

## D2. Worker separado da API, em modo polling

O lembrete precisa sair na hora mesmo que ninguém esteja usando o site, então existe um processo
que roda a cada minuto. Polling (o bot pergunta ao Telegram se há mensagens) dispensa URL pública
com HTTPS, o que permite rodar tudo localmente. Webhook fica para quando houver deploy.

## D3. Doses materializadas no banco

Em vez de só calcular as doses na hora, cada dose prevista vira uma linha em `administracoes`.
Motivo: o registro "tomou/pulou" precisa de algo onde ser gravado, o histórico precisa existir
mesmo se o medicamento mudar depois, e o worker precisa marcar o que já avisou. A chave única
(medicamento, horário) torna a geração idempotente.

## D4. Motor de agenda como função pura

A regra "quais doses existem entre A e B" é o ponto onde mais se erra (dia da semana, fim do
tratamento, fuso). Isolada de banco e relógio, ela é testada por tabela de casos e reaproveitada
pela API e pelo worker.

## D5. Reserva de alerta com `FOR UPDATE SKIP LOCKED`

Se houver dois workers (ex.: durante uma atualização), cada dose só pode ser avisada por um. A
linha é travada e marcada como avisada na mesma transação; o outro worker pula linhas travadas.
Se o envio falhar, a marca é desfeita.

## D6. Tolerância de 30 minutos e reenvio único

Depois de 30 minutos sem resposta a dose vira "atrasada" e o cuidador recebe um segundo aviso.
Só um: lembrete repetido vira ruído e a pessoa passa a ignorar todos. Doses atrasadas há mais de
uma hora (worker desligado) não geram mensagem.

## D7. Adesão conta só o que já podia ter sido registrado

Dose futura ou dentro da tolerância não entra na conta. "Sem registro" é mostrado separado de
"pulado": significa que ninguém marcou, não que o remédio não foi dado. O painel diz isso
explicitamente para não induzir conclusão errada.

## D8. Excluir só sem histórico; senão, desativar

Apagar um paciente com doses registradas apagaria o histórico do tratamento. Nesse caso a API
responde 409 e a tela oferece "Desativar", que para os lembretes e mantém tudo.

## D9. Sessão por cookie, não JWT no localStorage

Cookie HttpOnly não é lido por JavaScript (protege contra XSS roubar a sessão) e SameSite=Strict
bloqueia o envio a partir de outros sites (CSRF). O banco guarda só o hash do token, e o logout
invalida de verdade. A API serve o site na mesma origem, então não há CORS.

## D10. IA só transcreve, e com revisão humana obrigatória

Em saúde, um erro de leitura pode virar uma dose errada. Por isso: temperatura 0, saída em JSON
Schema, prompt que proíbe deduzir ou completar, validação Pydantic que descarta o que não bate, e
o resultado só pré-preenche o formulário. A imagem não é guardada nem registrada em log.

## D11. Deploy local por enquanto

Plataformas serverless (Vercel) não mantêm um processo rodando, e planos gratuitos que "dormem"
perderiam lembretes. A entrega atual é Docker Compose local + CI. Próximo passo: uma VM pequena
ou serviço com processo sempre ligado.

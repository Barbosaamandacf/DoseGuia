import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api, type Medicamento } from "../api";
import { dataBr, dataHora, descreverDias, quantidade, ROTULO_SITUACAO, ROTULO_STATUS } from "../util";

export function PacienteDetalhe() {
  const id = Number(useParams().id);
  const navegar = useNavigate();
  const cliente = useQueryClient();
  const paciente = useQuery({ queryKey: ["paciente", id], queryFn: () => api.paciente(id) });
  const meds = useQuery({ queryKey: ["medicamentos", id], queryFn: () => api.medicamentos(id) });
  const historico = useQuery({ queryKey: ["historico", id], queryFn: () => api.historico(id, 30) });

  const atualizar = () => {
    cliente.invalidateQueries({ queryKey: ["paciente", id] });
    cliente.invalidateQueries({ queryKey: ["pacientes"] });
    cliente.invalidateQueries({ queryKey: ["doses"] });
  };
  const ativo = useMutation({
    mutationFn: (valor: boolean) => api.ativoPaciente(id, valor),
    onSuccess: atualizar,
  });
  const excluir = useMutation({
    mutationFn: () => api.excluirPaciente(id),
    onSuccess: () => {
      atualizar();
      navegar("/pacientes");
    },
  });

  if (paciente.isPending) return <p aria-busy="true">Carregando…</p>;
  if (paciente.error) return <div className="mensagem erro">{paciente.error.message}</div>;
  const p = paciente.data;

  const lista = meds.data ?? [];
  const emUso = lista.filter((m) => m.situacao === "ativo");
  const aIniciar = lista.filter((m) => m.situacao === "a_iniciar");
  const encerrados = lista.filter((m) => m.situacao === "encerrado" || m.situacao === "suspenso");
  const erro = ativo.error ?? excluir.error;

  return (
    <>
      <div className="linha">
        <div>
          <h1>{p.nome}</h1>
          {p.data_nascimento && <p className="sutil">Nascimento: {dataBr(p.data_nascimento)}</p>}
          {!p.ativo && <span className="etiqueta suspenso">Cadastro desativado</span>}
        </div>
        <span className="espaco" />
        <Link to={`/pacientes/${id}/editar`} className="botao secundario">
          Editar dados
        </Link>
        {p.ativo && (
          <Link to={`/pacientes/${id}/medicamentos/novo`} className="botao">
            + Medicamento
          </Link>
        )}
      </div>
      {p.observacoes && <p style={{ marginTop: "0.5rem" }}>{p.observacoes}</p>}
      {erro && (
        <div className="mensagem erro" role="alert" style={{ marginTop: "1rem" }}>
          {erro.message}
        </div>
      )}

      <section className="cartao" style={{ marginTop: "1rem" }} aria-labelledby="titulo-telegram">
        <h3 id="titulo-telegram">{p.telegram_vinculado ? "🔔 Lembretes ligados no Telegram" : "🔕 Lembretes no Telegram"}</h3>
        {p.telegram_vinculado ? (
          <p className="sutil">Os lembretes deste paciente chegam no chat vinculado, com os botões Tomei e Pulei.</p>
        ) : (
          <>
            <p>Para receber os lembretes no celular, abra o bot e toque em Iniciar:</p>
            {p.link_telegram ? (
              <p>
                <a href={p.link_telegram} target="_blank" rel="noreferrer">
                  Abrir o bot no Telegram
                </a>
              </p>
            ) : (
              <p className="sutil">Bot não configurado no servidor.</p>
            )}
            <p className="sutil">
              Ou envie ao bot: <code>/start {p.codigo_vinculo}</code>
            </p>
          </>
        )}
      </section>

      <GrupoMedicamentos titulo="Em tratamento" itens={emUso} pacienteId={id} vazio="Nenhum medicamento em uso." />
      {aIniciar.length > 0 && <GrupoMedicamentos titulo="Ainda vão começar" itens={aIniciar} pacienteId={id} />}
      {encerrados.length > 0 && (
        <GrupoMedicamentos titulo="Encerrados e suspensos" itens={encerrados} pacienteId={id} />
      )}

      <h2>Histórico dos últimos 30 dias</h2>
      {historico.data?.length === 0 && <p className="sutil">Ainda não há doses no histórico.</p>}
      {historico.data && historico.data.length > 0 && (
        <div className="tabela-rolagem">
          <table>
            <caption className="pular-conteudo">Histórico de administrações</caption>
            <thead>
              <tr>
                <th>Previsto</th>
                <th>Medicamento</th>
                <th>Situação</th>
                <th>Registrado</th>
              </tr>
            </thead>
            <tbody>
              {historico.data.map((d) => (
                <tr key={d.id}>
                  <td>{dataHora(d.previsto_em)}</td>
                  <td>
                    {d.medicamento} {d.dosagem}
                  </td>
                  <td>
                    <span className={`etiqueta ${d.status}`}>
                      <span aria-hidden="true">{ROTULO_STATUS[d.status].icone}</span>{" "}
                      {d.status === "pendente" ? "Sem registro" : ROTULO_STATUS[d.status].texto}
                    </span>
                  </td>
                  <td>
                    {d.registrado_em ? `${dataHora(d.registrado_em)} (${d.origem === "bot" ? "Telegram" : "site"})` : "não registrado"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h2>Cadastro</h2>
      <div className="linha">
        {p.ativo ? (
          <button
            className="perigo"
            onClick={() => {
              if (confirm("Desativar este paciente? Os lembretes param e o histórico é mantido.")) ativo.mutate(false);
            }}
          >
            Desativar paciente
          </button>
        ) : (
          <button className="secundario" onClick={() => ativo.mutate(true)}>
            Reativar paciente
          </button>
        )}
        <button
          className="perigo"
          onClick={() => {
            if (confirm("Excluir definitivamente? Só é possível se não houver doses registradas.")) excluir.mutate();
          }}
        >
          Excluir
        </button>
      </div>
    </>
  );
}

function GrupoMedicamentos({
  titulo,
  itens,
  pacienteId,
  vazio,
}: {
  titulo: string;
  itens: Medicamento[];
  pacienteId: number;
  vazio?: string;
}) {
  return (
    <section>
      <h2>{titulo}</h2>
      {itens.length === 0 && vazio && <p className="sutil">{vazio}</p>}
      <div className="grade">
        {itens.map((m) => (
          <CartaoMedicamento key={m.id} m={m} pacienteId={pacienteId} />
        ))}
      </div>
    </section>
  );
}

function CartaoMedicamento({ m, pacienteId }: { m: Medicamento; pacienteId: number }) {
  const cliente = useQueryClient();
  const alternar = useMutation({
    mutationFn: () => api.ativoMedicamento(m.id, !m.ativo),
    onSuccess: () => {
      cliente.invalidateQueries({ queryKey: ["medicamentos", pacienteId] });
      cliente.invalidateQueries({ queryKey: ["paciente", pacienteId] });
      cliente.invalidateQueries({ queryKey: ["doses"] });
    },
  });
  return (
    <article className="cartao">
      <h3>
        {m.nome} <span style={{ fontWeight: 400 }}>{m.dosagem}</span>
      </h3>
      <p>
        <strong>{quantidade(m.quantidade_por_dose, m.unidade)}</strong> às{" "}
        <strong>{m.horarios.map((h) => h.slice(0, 5)).join(", ")}</strong>
      </p>
      <p className="sutil">{descreverDias(m.dias_semana)}</p>
      <p className="sutil">
        Desde {dataBr(m.data_inicio)}
        {m.data_fim && ` até ${dataBr(m.data_fim)}`}
      </p>
      {m.observacoes && <p>{m.observacoes}</p>}
      <div className="linha" style={{ gap: "0.4rem", margin: "0.5rem 0" }}>
        <span className={`etiqueta ${m.situacao}`}>{ROTULO_SITUACAO[m.situacao]}</span>
        {m.uso_continuo && <span className="etiqueta continuo">♾️ Uso contínuo</span>}
      </div>
      {alternar.error && <div className="mensagem erro">{alternar.error.message}</div>}
      <div className="linha" style={{ gap: "0.5rem" }}>
        <Link to={`/medicamentos/${m.id}/editar`} className="botao secundario">
          Editar
        </Link>
        <button className="secundario" disabled={alternar.isPending} onClick={() => alternar.mutate()}>
          {m.ativo ? "Suspender" : "Retomar"}
        </button>
      </div>
    </article>
  );
}

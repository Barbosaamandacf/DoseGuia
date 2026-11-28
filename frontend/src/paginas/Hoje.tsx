import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api, type Dose } from "../api";
import { dataExtenso, hojeIso, hora, ROTULO_STATUS, somarDias } from "../util";

/** Tela inicial: o que precisa ser dado hoje, em ordem de horário, com um toque para registrar. */
export function Hoje() {
  const [dia, setDia] = useState(hojeIso());
  const ehHoje = dia === hojeIso();
  const doses = useQuery({
    queryKey: ["doses", dia],
    queryFn: () => api.doses(dia),
    refetchInterval: 60_000, // acompanha registros feitos pelo Telegram
  });

  const pendentes = doses.data?.filter((d) => d.status === "pendente" || d.status === "atrasado") ?? [];

  return (
    <>
      <div className="linha">
        <div>
          <h1>{ehHoje ? "Hoje" : "Agenda"}</h1>
          <p className="sutil" style={{ textTransform: "capitalize" }}>
            {dataExtenso(dia)}
          </p>
        </div>
        <span className="espaco" />
        <button className="secundario" onClick={() => setDia(somarDias(dia, -1))} aria-label="Dia anterior">
          ← Anterior
        </button>
        {!ehHoje && (
          <button className="secundario" onClick={() => setDia(hojeIso())}>
            Hoje
          </button>
        )}
        <button className="secundario" onClick={() => setDia(somarDias(dia, 1))} aria-label="Próximo dia">
          Próximo →
        </button>
      </div>

      {doses.isPending && <p aria-busy="true">Carregando…</p>}
      {doses.error && <div className="mensagem erro">{doses.error.message}</div>}

      {doses.data && doses.data.length === 0 && (
        <div className="cartao">
          <p>Nenhum medicamento previsto para este dia.</p>
          <p>
            <Link to="/pacientes">Cadastrar pacientes e medicamentos</Link>
          </p>
        </div>
      )}

      {doses.data && doses.data.length > 0 && (
        <>
          <p style={{ margin: "1rem 0" }} aria-live="polite">
            {pendentes.length === 0
              ? "✅ Todas as doses deste dia foram registradas."
              : `${pendentes.length} de ${doses.data.length} doses ainda sem registro.`}
          </p>
          <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
            {doses.data.map((d) => (
              <ItemDose key={d.id} dose={d} dia={dia} />
            ))}
          </ul>
        </>
      )}
    </>
  );
}

function ItemDose({ dose, dia }: { dose: Dose; dia: string }) {
  const cliente = useQueryClient();
  const registrar = useMutation({
    mutationFn: (status: "tomado" | "pulado") => api.registrar(dose.id, status),
    onSuccess: () => {
      cliente.invalidateQueries({ queryKey: ["doses", dia] });
      cliente.invalidateQueries({ queryKey: ["painel"] });
      cliente.invalidateQueries({ queryKey: ["historico", dose.paciente_id] });
    },
  });
  const rotulo = ROTULO_STATUS[dose.status];
  const resolvida = dose.status === "tomado" || dose.status === "pulado";

  return (
    <li className={`cartao dose ${dose.status} ${resolvida ? "resolvida" : ""}`}>
      <span className="hora">{hora(dose.previsto_em)}</span>
      <div>
        <h3>
          {dose.medicamento} <span style={{ fontWeight: 400 }}>{dose.dosagem}</span>
        </h3>
        <p>
          <strong>{dose.quantidade}</strong> · {dose.paciente}
        </p>
        {dose.observacoes && <p className="sutil">{dose.observacoes}</p>}
        <span className={`etiqueta ${dose.status}`}>
          <span aria-hidden="true">{rotulo.icone}</span> {rotulo.texto}
          {resolvida && dose.registrado_em && ` às ${hora(dose.registrado_em)}`}
          {dose.origem === "bot" && " (Telegram)"}
        </span>
        {registrar.error && (
          <div className="mensagem erro" role="alert" style={{ marginTop: "0.5rem" }}>
            {registrar.error.message}
          </div>
        )}
      </div>
      {!resolvida && (
        <div className="acoes">
          <button
            className="ok"
            disabled={registrar.isPending}
            onClick={() => registrar.mutate("tomado")}
            aria-label={`Marcar ${dose.medicamento} das ${hora(dose.previsto_em)} como tomado`}
          >
            ✅ Tomou
          </button>
          <button
            className="secundario"
            disabled={registrar.isPending}
            onClick={() => registrar.mutate("pulado")}
            aria-label={`Marcar ${dose.medicamento} das ${hora(dose.previsto_em)} como pulado`}
          >
            Pulou
          </button>
        </div>
      )}
    </li>
  );
}
